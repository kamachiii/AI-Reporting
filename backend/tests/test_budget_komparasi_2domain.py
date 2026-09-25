"""Regresi insiden gate budget — komparasi 2 domain (servis vs penjualan).

Konteks nyata: pertanyaan "data perbandingan servis 20000km penjualan 2024"
-> LLM menulis satu query UNION ALL + subquery bersarang (kedalaman AST 22)
-> verifier menolak lewat budget lama 18 -> user melihat 422 "Pertanyaan
terlalu kompleks".

Fix yang dijaga file ini:
- `BUDGET_LLM_TIER2` (sql_guard): kedalaman AST jalur SQL buatan LLM 18 -> 25;
  anggaran lain TIDAK dilonggarkan (join 6, CTE 4, UNION 3 tetap).
- prompt vanna melarang UNION ALL untuk komparasi 2 domain (arahkan CASE WHEN
  / scalar subquery) — cegah SQL terlalu dalam sejak awal.
- pesan 422 gate=budget + kedalaman AST dihumanisasi (saran pecah per domain).
"""
import asyncio

from app.services.sql_guard import (
    BUDGET_LLM_TIER2,
    DEFAULT_BUDGET,
    _kedalaman_ast,
    verify_sql,
)

# Bentuk SQL yang benar-benar ditolak di insiden: komparasi 2 domain dalam satu
# query, UNION ALL + subquery bersarang (kedalaman AST 22).
SQL_KOMPARASI_2_DOMAIN = (
    "SELECT 'servis' AS domain, (SELECT COUNT(*) FROM service_records s "
    "WHERE s.kendaraan_id IN (SELECT k.id FROM kendaraan k WHERE k.id IN "
    "(SELECT kendaraan_id FROM service_records WHERE km IN (SELECT km FROM "
    "service_records WHERE km = 20000)))) AS jumlah "
    "UNION ALL "
    "SELECT 'penjualan' AS domain, (SELECT COUNT(*) FROM penjualan p "
    "WHERE p.kendaraan_id IN (SELECT k.id FROM kendaraan k WHERE k.id IN "
    "(SELECT kendaraan_id FROM penjualan WHERE EXTRACT(YEAR FROM tanggal) IN "
    "(SELECT EXTRACT(YEAR FROM tanggal) FROM penjualan "
    "WHERE EXTRACT(YEAR FROM tanggal) = 2024)))) AS jumlah"
)


def _subquery_bertumpuk(dalam: int) -> str:
    """Subquery IN bersarang `dalam` tingkat (bentuk nalar-DoS)."""
    sql = "SELECT penjualan_id FROM detail_penjualan"
    for _ in range(dalam):
        sql = ("SELECT penjualan_id FROM detail_penjualan "
               "WHERE penjualan_id IN (" + sql + ")")
    return "SELECT * FROM penjualan WHERE id IN (" + sql + ")"


def _rantai_union(n_cabang: int) -> str:
    cabang = ["SELECT merek FROM kendaraan"] + [
        "SELECT model FROM kendaraan" for _ in range(n_cabang - 1)]
    return " UNION ALL ".join(cabang)


def _rantai_cte(n: int) -> str:
    definisi = "a1 AS (SELECT * FROM penjualan)"
    for i in range(2, n + 1):
        definisi += f", a{i} AS (SELECT * FROM a{i - 1})"
    return f"WITH {definisi} SELECT * FROM a{n}"


def test_sql_insiden_kedalaman_ast_22():
    """SQL uji harus memang berkedalaman 22 (bukan 18/meremehkan insiden)."""
    import sqlglot

    tree = sqlglot.parse_one(SQL_KOMPARASI_2_DOMAIN, read="postgres")
    assert _kedalaman_ast(tree) == 22


def test_budget_llm_tier2_naik_25_dan_budget_lain_tetap():
    assert BUDGET_LLM_TIER2["kedalaman_ast"] == 25
    # Hanya kedalaman AST yang dioverride; join/CTE/UNION tetap ikut default.
    assert set(BUDGET_LLM_TIER2) == {"kedalaman_ast"}
    assert DEFAULT_BUDGET["jumlah_join"] == 6
    assert DEFAULT_BUDGET["jumlah_cte"] == 4
    assert DEFAULT_BUDGET["jumlah_union"] == 3


def test_insiden_budget_lama_menolak_budget_baru_lolos(schema_config_dealer):
    """Reproduksi insiden: depth 22 ditolak di 18, lolos di 25."""
    lama = verify_sql(SQL_KOMPARASI_2_DOMAIN, schema_config_dealer,
                      budget={"kedalaman_ast": 18})
    assert lama["ok"] is False
    assert lama["gate"] == "budget"
    assert "22" in lama["reason"] and "18" in lama["reason"]

    baru = verify_sql(SQL_KOMPARASI_2_DOMAIN, schema_config_dealer,
                      budget=BUDGET_LLM_TIER2)
    assert baru["ok"] is True, baru
    assert "LIMIT 500" in baru["detail"]["final_sql"]


def test_jalur_vanna_llm_memakai_budget_tier2(monkeypatch, schema_config_dealer):
    """Jalur vanna mengoper BUDGET_LLM_TIER2 -> SQL insiden (depth 22) LOLOS.

    Verifier dimock hanya sebagai jembatan ke `verify_sql` ASLI, sehingga test
    ini membuktikan rantai penuh: budget yang dipakai jalur LLM + SQL komparasi
    2 domain yang dulu ditolak kini diterima (tidak SqlGuardError/422).
    """
    from app.services import vanna_engine

    dipakai = {}

    async def fake_verify_and_execute(pool, sql, sc, *, params=None,
                                      kb_forbidden=None, row_cap=500,
                                      budget=None):
        dipakai["budget"] = budget
        verdict = verify_sql(sql, sc, kb_forbidden=kb_forbidden, budget=budget)
        return {"verdict": verdict,
                "result": {"columns": [], "rows": [], "truncated": False}}

    monkeypatch.setattr(vanna_engine, "verify_and_execute",
                        fake_verify_and_execute)
    hasil = asyncio.run(vanna_engine._eksekusi_vanna_terverifikasi(
        None, SQL_KOMPARASI_2_DOMAIN, schema_config_dealer, []))
    assert dipakai["budget"] == BUDGET_LLM_TIER2
    assert hasil == {"columns": [], "rows": [], "truncated": False}


def test_jalur_vanna_budget_lama_masih_menolak(monkeypatch,
                                               schema_config_dealer):
    """Kontrol: dengan budget lama 18 jalur vanna tetap fail-closed (422)."""
    from app.services import vanna_engine
    from app.services.sql_guard import SqlGuardError

    async def fake_verify_and_execute(pool, sql, sc, *, params=None,
                                      kb_forbidden=None, row_cap=500,
                                      budget=None):
        verdict = verify_sql(sql, sc, kb_forbidden=kb_forbidden,
                             budget={"kedalaman_ast": 18})
        return {"verdict": verdict, "result": None}

    monkeypatch.setattr(vanna_engine, "verify_and_execute",
                        fake_verify_and_execute)
    try:
        asyncio.run(vanna_engine._eksekusi_vanna_terverifikasi(
            None, SQL_KOMPARASI_2_DOMAIN, schema_config_dealer, []))
    except SqlGuardError as e:
        assert "gate budget" in str(e)
        assert "22" in str(e)
    else:  # pragma: no cover - guard fail-closed hilang
        raise AssertionError("budget lama 18 seharusnya tetap menolak")


def test_prompt_vanna_melarang_union_all_untuk_komparasi_2_domain():
    """LLM diarahkan memakai CASE WHEN / scalar subquery sejak awal."""
    from app.services.vanna_engine import susun_prompt_vanna

    p = susun_prompt_vanna(
        "data perbandingan servis 20000km penjualan 2024", "table srvt_wo")
    assert "KOMPARASI 2 DOMAIN" in p
    assert "JANGAN pakai UNION ALL" in p
    assert "CASE WHEN" in p
    assert "scalar subquery" in p
    # Efisiensi: dorong agregasi sekali-jalan agar tidak kena timeout eksekusi.
    assert "SEKALI-JALAN" in p


def test_pesan_422_budget_kedalaman_menyarankan_pecah_per_domain():
    from app.routers.chat import _pesan_verifier_humanis

    p = _pesan_verifier_humanis("budget", "kedalaman AST 22 melebihi budget 25")
    assert "AST" not in p and "budget" not in p.lower()
    assert "2 pertanyaan terpisah" in p
    assert "data servis" in p and "data penjualan" in p


def test_pesan_422_budget_non_kedalaman_tetap_pesan_umum():
    from app.routers.chat import _pesan_verifier_humanis

    p = _pesan_verifier_humanis("budget", "jumlah UNION 5 melebihi budget 3")
    assert "terlalu kompleks" in p and "UNION" not in p


def test_budget_lain_tetap_menolak_kueri_terlalu_lebar(schema_config_dealer):
    """Kenaikan kedalaman TIDAK melonggarkan join/CTE/UNION."""
    assert verify_sql(_rantai_union(4), schema_config_dealer,
                      budget=BUDGET_LLM_TIER2)["ok"] is True
    tolak_union = verify_sql(_rantai_union(5), schema_config_dealer,
                             budget=BUDGET_LLM_TIER2)
    assert tolak_union["gate"] == "budget"
    assert "UNION" in tolak_union["reason"]

    assert verify_sql(_rantai_cte(4), schema_config_dealer,
                      budget=BUDGET_LLM_TIER2)["ok"] is True
    tolak_cte = verify_sql(_rantai_cte(5), schema_config_dealer,
                           budget=BUDGET_LLM_TIER2)
    assert tolak_cte["gate"] == "budget"
    assert "CTE" in tolak_cte["reason"]


def test_nalar_dos_bentuk_dalam_tetap_ditolak_budget_baru(schema_config_dealer):
    """Depth 32 (bentuk serangan) TIDAK ikut lolos oleh budget 25."""
    v = verify_sql(_subquery_bertumpuk(6), schema_config_dealer,
                   budget=BUDGET_LLM_TIER2)
    assert v["ok"] is False
    assert v["gate"] == "budget"
    assert "32" in v["reason"]


def test_komparasi_1_domain_tidak_rusak(schema_config_dealer):
    """Komparasi dalam satu domain (antar tahun) tetap lolos apa adanya."""
    sql = ("SELECT EXTRACT(YEAR FROM tanggal) AS tahun, COUNT(*) AS jumlah "
           "FROM penjualan WHERE harga_deal > 0 "
           "GROUP BY EXTRACT(YEAR FROM tanggal)")
    assert verify_sql(sql, schema_config_dealer)["ok"] is True
    assert verify_sql(sql, schema_config_dealer,
                      budget=BUDGET_LLM_TIER2)["ok"] is True
