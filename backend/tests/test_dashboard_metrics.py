"""F5 — Test builder metrik dashboard (murni, tanpa DB).

Kontrak yang dikunci:
- Semua SQL single SELECT read-only berparameter ($n), tanpa literal tanggal.
- Profit unit memakai modal HP (join norangka); profit bengkel = grandtotal - discount.
- Filter cabang: daftar kosong -> semua (IS NULL ...), terisi -> ANY($n).
- deteksi_kemampuan: skema Otobitz penuh -> semua True; skema dummy
  (5 tabel) -> hanya sebagian (degradasi anggun, bukan mati total).
"""
import copy
import pytest

from app.services import dashboard_metrics as dm


def _skema_otobitz():
    def tab(*kolom):
        return {"columns": [{"name": k, "type": "character varying",
                             "nullable": True, "default": None} for k in kolom],
                "primary_key": [], "foreign_keys": [], "sample_rows": []}
    return {"tables": {
        "untt_penjualan": tab("nomor", "tanggal", "norangka", "hjakhir",
                              "hjunit", "diskon", "batal", "retur", "kode_cabang"),
        "untt_pesanankendaraan": tab("nomor", "tanggal", "batal", "kode_bank",
                                     "kode_cabang", "jumlahpenjualan",
                                     "jumlahmatching"),
        "untt_datakendaraan": tab("norangka", "kode_tipe", "hpunit", "hpdpp",
                                  "hpppn", "hppbm", "hpbbn", "hjakhir", "nopenjualan"),
        "untm_tipe": tab("kode", "nama"),
        "srvt_wo": tab("nomor", "tanggal", "batal", "penerima", "kode_cabang"),
        "srvt_faktur": tab("nomor", "tanggal", "batal", "grandtotal",
                           "discount", "total_jasa", "total_parts",
                           "kode_cabang"),
        "srvt_stockparts": tab("kode_parts", "stockawal", "masuk", "keluar",
                               "kode_cabang"),
        "untt_pesananaccessories": tab("nomor"),
        "srv_vw_daftarumurpiutang": tab("belumjt", "jtsampai30", "jtsampai60",
                                           "jtsampai90", "jtlebih90", "kode_cabang"),
        "srv_vw_daftarumurhutang": tab("belumjt", "jtsampai30", "jtsampai60",
                                         "jtsampai90", "jtlebih90", "kode_cabang"),
        "glbm_cabang": tab("kode", "nama"),
    }}


def test_kemampuan_otobitz_penuh():
    mampu = dm.deteksi_kemampuan(_skema_otobitz())
    assert all(mampu.values()), mampu


def test_kemampuan_dummy_sebagian(schema_config_dealer):
    mampu = dm.deteksi_kemampuan(schema_config_dealer)
    # Skema dummy tidak punya tabel Otobitz -> semua False kecuali aman
    assert mampu["spk"] is False
    assert mampu["faktur"] is False
    assert mampu["ar_aging"] is False
    assert mampu["filter_cabang"] is False


def test_sql_spk_tanpa_literal():
    sql, params = dm.sql_spk_ringkasan(dm.PROFIL_OTOBITZ, "2025-01-01",
                                       "2025-02-01", [])
    assert "2025" not in sql  # tanggal hanya via $1/$2
    assert params == ["2025-01-01", "2025-02-01", None]
    assert "batal" in sql and "outstanding" in sql


def test_sql_cabang_terisi():
    sql, params = dm.sql_penjualan_ringkasan(dm.PROFIL_OTOBITZ, "2025-01-01",
                                             "2025-02-01", ["210"])
    assert "ANY($3::text[])" in sql
    assert params[2] == ["210"]


def test_sql_unit_nilai_komponen_transparan():
    sql, _ = dm.sql_unit_nilai(dm.PROFIL_OTOBITZ, "2025-01-01",
                               "2025-02-01", [])
    assert "JOIN" in sql and "norangka" in sql
    for k in ("hpunit", "hpdpp"):
        assert k in sql
    assert "hjakhir" in sql
    # DILARANG klaim profit: tidak boleh ada kolom 'profit' hasil hitung
    assert " AS profit" not in sql


def test_sql_faktur_profit_proxy():
    sql, _ = dm.sql_faktur_ringkasan(dm.PROFIL_OTOBITZ, "2025-01-01",
                                     "2025-02-01", [])
    assert "grandtotal" in sql and "discount" in sql


def test_sql_aging_view_bucket():
    sql, params = dm.sql_ar_aging(dm.PROFIL_OTOBITZ, [])
    assert "jtsampai30" in sql and "jtlebih90" in sql
    assert params == [None]


def test_sql_stock_order_sisa():
    sql, _ = dm.sql_stock_menipis(dm.PROFIL_OTOBITZ, [], limit=10)
    assert "stockawal + masuk - keluar" in sql
    assert "LIMIT 10" in sql


def test_scope_semua_builder_dashboard_diverifikasi_pada_skema_penuh():
    schema = _skema_otobitz()
    builders = [
        (dm.sql_spk_ringkasan, True), (dm.sql_spk_bulanan, True),
        (dm.sql_penjualan_ringkasan, True), (dm.sql_penjualan_bulanan, True),
        (dm.sql_unit_nilai, True), (dm.sql_top_tipe, True),
        (dm.sql_top_leasing, True), (dm.sql_wo_ringkasan, True),
        (dm.sql_wo_bulanan, True), (dm.sql_wo_per_sa, True),
        (dm.sql_faktur_ringkasan, True), (dm.sql_faktur_bulanan, True),
        (dm.sql_stock_menipis, False), (dm.sql_ar_aging, False),
        (dm.sql_ap_aging, False),
    ]
    for builder, needs_date_range in builders:
        if needs_date_range:
            sql, _ = builder(dm.PROFIL_OTOBITZ, "2025-01-01", "2025-02-01", [])
        else:
            sql, _ = builder(dm.PROFIL_OTOBITZ, [])
        assert dm.alasan_scope_metrik(sql, schema, schema) is None, builder.__name__

    sql, _ = dm.sql_daftar_cabang(dm.PROFIL_OTOBITZ)
    assert dm.alasan_scope_metrik(sql, schema, schema) is None


def test_scope_metrik_membedakan_tabel_dan_kolom_role():
    full = {"tables": {
        "allowed_data": {"columns": [{"name": "id"}]},
        "restricted_data": {"columns": [{"name": "amount"}]},
    }}
    effective = {"tables": {
        "allowed_data": {"columns": [{"name": "id"}]},
    }}
    assert dm.alasan_scope_metrik(
        "SELECT amount FROM restricted_data", effective, full) == "role_scope"

    effective_with_table = {"tables": {
        "allowed_data": {"columns": [{"name": "id"}, {"name": "amount"}]},
    }}
    full_with_secret = {"tables": {
        "allowed_data": {"columns": [{"name": "id"}, {"name": "amount"},
                                       {"name": "secret"}]},
    }}
    role_schema = {"tables": {
        "allowed_data": {"columns": [{"name": "id"}, {"name": "amount"}]},
    }}
    assert dm.alasan_scope_metrik(
        "SELECT d.secret FROM allowed_data d", role_schema,
        full_with_secret) == "role_scope"
    assert dm.alasan_scope_metrik(
        "SELECT d.amount FROM allowed_data d", effective_with_table,
        full_with_secret) is None


def test_scope_metrik_gagal_tutup_untuk_sql_tidak_terverifikasi():
    schema = {"tables": {"allowed_data": {"columns": [{"name": "id"}]}}}
    assert dm.alasan_scope_metrik("SELECT FROM", schema, schema) == "scope_unverifiable"
    assert dm.alasan_scope_metrik("DELETE FROM allowed_data", schema, schema) == "scope_unverifiable"


def test_tanpa_interpolasi_input_user():
    """Nilai tanggal/cabang TIDAK BOLEH muncul di teks SQL (wajib via params).

    Ini pengganti gerbang verifier untuk SQL dashboard: SQL 100% dari kode.
    """
    aneh_tanggal = "2025-13-99'; DROP TABLE x; --"
    aneh_cabang = ["210'; DROP TABLE y; --"]
    builders = [
        dm.sql_spk_ringkasan, dm.sql_spk_bulanan, dm.sql_penjualan_ringkasan,
        dm.sql_penjualan_bulanan, dm.sql_unit_nilai, dm.sql_top_tipe,
        dm.sql_top_leasing, dm.sql_wo_ringkasan, dm.sql_wo_bulanan,
        dm.sql_wo_per_sa, dm.sql_faktur_ringkasan, dm.sql_faktur_bulanan,
    ]
    for b in builders:
        sql, params = b(dm.PROFIL_OTOBITZ, aneh_tanggal, aneh_tanggal,
                        aneh_cabang)
        assert "DROP" not in sql
        assert aneh_tanggal not in sql
        assert params[0] == aneh_tanggal and params[2] == aneh_cabang
    sql, params = dm.sql_ar_aging(dm.PROFIL_OTOBITZ, aneh_cabang)
    assert "DROP" not in sql and params == [aneh_cabang]


@pytest.mark.anyio
async def test_dashboard_tidak_mengeksekusi_metrik_di_luar_scope(monkeypatch):
    from datetime import date
    from unittest.mock import AsyncMock
    from app.routers import dashboard

    effective = {"tables": {"allowed_data": {"columns": [{"name": "id"}]}}}
    full = {"tables": {
        "allowed_data": {"columns": [{"name": "id"}]},
        "restricted_data": {"columns": [{"name": "amount"}]},
    }}
    execute = AsyncMock(return_value={"ok": True, "rows": []})
    monkeypatch.setattr(dm, "jalankan_metrik", execute)
    builder = lambda *_: ("SELECT amount FROM restricted_data", [])

    name, result = await dashboard._satu_metrik(
        object(), effective, full, "B1", dm.PROFIL_OTOBITZ, {}, "restricted",
        None, builder, date(2025, 1, 1), date(2025, 2, 1), [])

    assert name == "restricted"
    assert result == {"ok": False, "available": False,
                      "alasan": "di_luar_scope_role"}
    execute.assert_not_awaited()


@pytest.mark.anyio
async def test_dashboard_gagal_tutup_sql_metrik_tidak_terverifikasi(monkeypatch):
    from datetime import date
    from unittest.mock import AsyncMock
    from app.routers import dashboard

    schema = {"tables": {"allowed_data": {"columns": [{"name": "id"}]}}}
    execute = AsyncMock(return_value={"ok": True, "rows": []})
    monkeypatch.setattr(dm, "jalankan_metrik", execute)
    builder = lambda *_: ("SELECT FROM", [])

    _, result = await dashboard._satu_metrik(
        object(), schema, schema, "B1", dm.PROFIL_OTOBITZ, {}, "unknown",
        None, builder, date(2025, 1, 1), date(2025, 2, 1), [])

    assert result["available"] is False
    assert result["alasan"] == "scope_metrik_tidak_dapat_diverifikasi"
    execute.assert_not_awaited()


@pytest.mark.anyio
async def test_daftar_cabang_tidak_membaca_glbm_di_luar_scope(monkeypatch):
    from unittest.mock import AsyncMock
    from app.routers import dashboard

    pool = object()
    schema = {"tables": {"allowed_data": {"columns": [{"name": "id"}]}}}
    monkeypatch.setattr(dashboard, "cek_rate_limit", lambda _user_id: None)
    monkeypatch.setattr(dashboard, "_konteks_tenant",
                        AsyncMock(return_value=(pool, schema, {}, schema)))
    execute = AsyncMock(return_value={"ok": True, "rows": []})
    monkeypatch.setattr(dm, "jalankan_metrik", execute)

    result = await dashboard.daftar_cabang(
        branch_code="B1", user={"user_id": 7, "allowed_branches": ["B1"]})

    assert result == {"cabang": [{"kode": "B1", "nama": "B1"}]}
    execute.assert_not_awaited()


@pytest.mark.anyio
async def test_dashboard_memakai_role_yang_ditetapkan_untuk_cabang(monkeypatch):
    from unittest.mock import AsyncMock
    from app.routers import dashboard

    schema = {"tables": {"allowed_data": {"columns": [{"name": "id"}]}}}
    user = {
        "user_id": 7,
        "role": "direksi",
        "allowed_branches": ["B1"],
        "branch_roles": {"B1": "sales_supervisor"},
    }
    tenant = {"schema_config_json": schema}
    core_pool = object()
    tenant_pool = object()
    scoped_users = []

    async def resolve_tenant(_pool, branch_code):
        assert branch_code == "B1"
        return tenant

    async def scoped_schema(_pool, _tenant, scoped_user):
        scoped_users.append(scoped_user)
        return schema, [], True, schema, {}

    class Manager:
        async def get_pool(self, _tenant):
            return tenant_pool

    monkeypatch.setattr(dashboard, "get_core_pool", AsyncMock(return_value=core_pool))
    monkeypatch.setattr(dashboard, "resolve_tenant", resolve_tenant)
    monkeypatch.setattr(dashboard, "validate_snapshot", lambda *_: None)
    monkeypatch.setattr(dashboard, "get_tenant_pool_manager", lambda: Manager())
    monkeypatch.setattr("app.services.vanna_engine._sc_berperan", scoped_schema)

    result = await dashboard._konteks_tenant("B1", user)

    assert result[0] is tenant_pool
    assert scoped_users == [{**user, "role": "sales_supervisor"}]
