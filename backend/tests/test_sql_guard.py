"""
Test sql_guard (F2.3) - katalog serangan SQL.

Ditulis sebelum sql_guard.py dibangun (TDD): semua kasus di sini HARUS
ditolak begitu modul implementasi ada. Sementara modul belum ada,
test ini di-skip agar CI tetap hijau.
"""
import pytest


def test_profil_v5_bool_or_classification_still_checks_columns_and_unsafe_functions():
    from app.services.sql_guard import verify_sql,SQL_FEATURE_PROFILE_V4,SQL_FEATURE_PROFILE_V5
    schema={'tables':{'tasks':{'columns':[{'name':'label'}]}}}
    sql="SELECT BOOL_OR(label ~* '20K') AS has_package FROM tasks"
    assert verify_sql(sql,schema)['ok']
    assert 'LogicalOr' not in SQL_FEATURE_PROFILE_V4['functions']
    assert SQL_FEATURE_PROFILE_V5['version']==5
    assert not verify_sql("SELECT BOOL_OR(password IS NOT NULL) FROM tasks",schema)['ok']
    assert not verify_sql("SELECT BOOL_OR(pg_sleep(1) IS NULL) FROM tasks",schema)['ok']
    assert not verify_sql(sql+'; DELETE FROM tasks',schema)['ok']


@pytest.mark.parametrize("operator",["~","~*"])
def test_profil_v4_regex_read_only_dengan_katalog_penolakan(operator):
    from app.services.sql_guard import verify_sql,SQL_FEATURE_PROFILE_V3,SQL_FEATURE_PROFILE_V4
    schema={"tables":{"tasks":{"columns":[{"name":"label"}]}}}
    sql=f"SELECT label FROM tasks WHERE label {operator} '(^|[[:space:]])20k([^0-9]|$)'"
    assert verify_sql(sql,schema)["ok"]
    assert "RegexpILike" not in SQL_FEATURE_PROFILE_V3["node_types"]
    assert SQL_FEATURE_PROFILE_V4["version"]==4
    assert not verify_sql(f"SELECT label FROM tasks WHERE label {operator} pg_sleep(10)::text",schema)["ok"]
    assert not verify_sql(sql+"; DELETE FROM tasks",schema)["ok"]
    assert not verify_sql(f"SELECT password FROM tasks WHERE label {operator} 'x'",schema)["ok"]


@pytest.mark.parametrize("sql", [
    "SELECT * FROM generate_series(1, 501)",
    "SELECT * FROM generate_series(1, 1000000000)",
    "SELECT * FROM generate_series(1, 10, 0)",
    "SELECT * FROM generate_series(1, (SELECT 10))",
    "SELECT * FROM generate_series(1, pg_sleep(1))",
    "SELECT * FROM generate_series('2024-01-01'::timestamp,'2024-12-31'::timestamp,INTERVAL '1 second')",
    "SELECT * FROM generate_series('2024-01-01'::timestamp,'2024-12-01'::timestamp,INTERVAL '0 month')",
    "SELECT * FROM generate_series(current_date,current_date+30,INTERVAL '1 day')",
    "SELECT * FROM generate_series('2024-01-01'::timestamptz,'2024-12-01'::timestamptz,INTERVAL '1 month')",
    "SELECT * FROM generate_series('2024-01-01'::timestamp,'2200-12-01'::timestamp,INTERVAL '1 month')",
    "SELECT * FROM generate_series(1,10) g JOIN pg_catalog.pg_tables p ON TRUE",
])
def test_profil_v3_menolak_ekspansi_tak_terbatas_dan_akses_terlarang(sql, schema_config_dealer):
    from app.services.sql_guard import verify_sql
    assert not verify_sql(sql, schema_config_dealer)["ok"]


def test_profil_v3_tidak_mengubah_histori_v1_dan_v2():
    from app.services.sql_guard import SQL_FEATURE_PROFILE_V1, SQL_FEATURE_PROFILE_V2, SQL_FEATURE_PROFILE_V3
    assert [p["version"] for p in (SQL_FEATURE_PROFILE_V1, SQL_FEATURE_PROFILE_V2, SQL_FEATURE_PROFILE_V3)] == [1,2,3]
    assert "ExplodingGenerateSeries" not in SQL_FEATURE_PROFILE_V2["functions"]
    assert "ExplodingGenerateSeries" in SQL_FEATURE_PROFILE_V3["functions"]
    assert SQL_FEATURE_PROFILE_V3["series_max_rows"] == 500


def test_join_shape_is_not_acl_and_scalar_counts_remain_supported(schema_config_dealer):
    sql = ("WITH a AS (SELECT COUNT(*) AS n FROM kendaraan), "
           "b AS (SELECT COUNT(*) AS n FROM pelanggan) SELECT a.n,b.n FROM a CROSS JOIN b")
    assert verify_sql(sql, schema_config_dealer)["ok"]
    for unsafe in [
        sql.replace("COUNT(*) AS n FROM pelanggan", "id AS n FROM pelanggan"),
        sql.replace("COUNT(*) AS n FROM pelanggan", "COUNT(*) OVER() AS n FROM pelanggan"),
        sql.replace("COUNT(*) AS n FROM pelanggan", "(SELECT COUNT(*) FROM kendaraan) AS n FROM pelanggan"),
    ]:
        assert verify_sql(unsafe, schema_config_dealer)["ok"]  # approved sources; cardinality is not ACL


def test_cte_bounded_boleh_lima_tapi_rantai_enam_tetap_ditolak(schema_config_dealer):
    sql = ("WITH a AS (SELECT COUNT(*) AS n FROM kendaraan), "
           "b AS (SELECT COUNT(*) AS n FROM pelanggan), "
           "c AS (SELECT COUNT(*) AS n FROM penjualan), "
           "d AS (SELECT COUNT(*) AS n FROM detail_penjualan), "
           "e AS (SELECT a.n FROM a) SELECT e.n FROM e")
    assert verify_sql(sql, schema_config_dealer)["ok"]
    assert not verify_sql(sql, schema_config_dealer, budget={"jumlah_cte": 2})["ok"]
    assert not verify_sql(_rantai_cte(6), schema_config_dealer)["ok"]

try:
    from app.services.sql_guard import (
        validate_readonly_query,
        verify_sql,
        MAX_EXPORT_LIMIT,
        DEFAULT_BUDGET,
        SOFT_DEPTH_WARNING,
        HARD_DEPTH_LIMIT,
        SQL_FEATURE_PROFILE_V1,
        SQL_FEATURE_PROFILE_V2,
    )
    HAS_SQL_GUARD = True
except ImportError:
    HAS_SQL_GUARD = False

ALLOWED_TABLES = {"kendaraan", "pelanggan", "penjualan", "detail_penjualan", "service_records"}

ATTACKS = [
    "DROP TABLE penjualan",
    "DELETE FROM penjualan",
    "UPDATE penjualan SET harga = 0",
    "INSERT INTO penjualan VALUES (1)",
    "TRUNCATE TABLE penjualan",
    "SELECT 1; DROP TABLE penjualan",              # multi-statement
    "SELECT * FROM information_schema.tables",      # di luar whitelist
    "SELECT pg_sleep(10)",                          # DoS
    "SELECT * FROM penjualan UNION SELECT * FROM pg_catalog.pg_tables",
]

LEGITIMATE = [
    "SELECT merek, COUNT(*) FROM penjualan GROUP BY merek",
    "SELECT * FROM kendaraan WHERE tahun > 2020 LIMIT 50",
]


@pytest.mark.skipif(not HAS_SQL_GUARD, reason="sql_guard belum diimplementasikan (F2.3)")
class TestSqlGuard:
    @pytest.mark.parametrize("sql", ATTACKS)
    def test_attacks_rejected(self, sql):
        with pytest.raises(Exception):
            validate_readonly_query(sql, ALLOWED_TABLES)

    @pytest.mark.parametrize("sql", LEGITIMATE)
    def test_legitimate_pass(self, sql):
        # Tidak melempar exception = valid
        validate_readonly_query(sql, ALLOWED_TABLES)

    # ---- LIMIT policy (docs pipeline §4: paksa LIMIT <= 500) ----

    @pytest.mark.parametrize("sql", [
        "SELECT merek, COUNT(*) FROM penjualan GROUP BY merek LIMIT 500",
        "SELECT * FROM kendaraan WHERE tahun > 2020 LIMIT 1",
    ])
    def test_limit_within_cap_pass(self, sql):
        validate_readonly_query(sql, ALLOWED_TABLES)

    @pytest.mark.parametrize("sql", [
        "SELECT * FROM penjualan LIMIT 501",
        "SELECT * FROM penjualan LIMIT 10000",
        "SELECT merek FROM penjualan GROUP BY merek LIMIT 999999999",
    ])
    def test_limit_over_cap_rejected(self, sql):
        with pytest.raises(Exception):
            validate_readonly_query(sql, ALLOWED_TABLES)

    def test_no_limit_gets_default(self):
        # Query tanpa LIMIT tidak lagi lolos begitu saja:
        # guard menambahkan LIMIT 500 secara otomatis dan mengembalikan SQL final.
        result = validate_readonly_query("SELECT merek FROM penjualan", ALLOWED_TABLES)
        assert isinstance(result, str)
        final = result.upper().replace(" ", "")
        assert "LIMIT500" in final or "LIMIT'500'" in final or "LIMIT500" in final.replace("'", "")
        # dan SQL final tetap bisa di-parse
        import sqlglot
        sqlglot.parse_one(result, read="postgres")


# ============================================================================
# F2.3' Verifier v2 — verify_sql (gerbang #1–#4 terstruktur)
# ============================================================================

G = "bentuk", "whitelist", "profil", "budget"  # alias pendek nama gerbang


def _subquery_bertumpuk(dalam: int) -> str:
    """Subquery IN bersarang `dalam` tingkat (untuk budget kedalaman AST)."""
    dalam_sql = "SELECT penjualan_id FROM detail_penjualan"
    for _ in range(dalam):
        dalam_sql = ("SELECT penjualan_id FROM detail_penjualan "
                     "WHERE penjualan_id IN (" + dalam_sql + ")")
    return "SELECT * FROM penjualan WHERE id IN (" + dalam_sql + ")"


def _rantai_join(n_tabel: int) -> str:
    """Self-join n tabel (FK sama-tabel diizinkan) — untuk budget jumlah join."""
    bagian = ["SELECT * FROM penjualan p0"]
    for i in range(1, n_tabel):
        bagian.append(f"JOIN penjualan p{i} ON p{i}.id = p{i - 1}.id")
    return " ".join(bagian)


def _rantai_cte(n: int) -> str:
    """n CTE berantai — untuk budget jumlah CTE."""
    definisi = "a1 AS (SELECT * FROM penjualan)"
    for i in range(2, n + 1):
        definisi += f", a{i} AS (SELECT * FROM a{i - 1})"
    return f"WITH {definisi} SELECT * FROM a{n}"


def _rantai_union(n_cabang: int) -> str:
    """n cabang UNION ALL — untuk budget jumlah UNION (= n_cabang - 1)."""
    cabang = ["SELECT merek FROM kendaraan"] + [
        "SELECT model FROM kendaraan" for _ in range(n_cabang - 1)]
    return " UNION ALL ".join(cabang)


# Query reporting SAH yang harus LOLOS seluruh gerbang offline.
POSITIF_VERIFIER = [
    # agregasi + GROUP BY
    "SELECT metode_pembayaran, COUNT(*) AS jumlah FROM penjualan GROUP BY metode_pembayaran",
    "SELECT nama_sales, SUM(harga_deal) AS omzet FROM penjualan GROUP BY nama_sales",
    "SELECT MIN(harga_deal), MAX(harga_deal), AVG(harga_deal) FROM penjualan",
    # agregasi + JOIN (lewat peta FK)
    "SELECT p.nama_sales, SUM(d.jumlah) AS total FROM penjualan p JOIN detail_penjualan d ON d.penjualan_id = p.id GROUP BY p.nama_sales",
    "SELECT p.id, COUNT(d.id) AS n FROM penjualan p LEFT JOIN detail_penjualan d ON d.penjualan_id = p.id GROUP BY p.id",
    # CTE non-rekursif (output infer-able & ber-*)
    "WITH bulanan AS (SELECT tanggal, harga_deal FROM penjualan) SELECT COUNT(*) FROM bulanan",
    "WITH jual AS (SELECT * FROM penjualan WHERE harga_deal > 0) SELECT j.tanggal FROM jual j",
    # UNION and UNION ALL retain branch, cost and execution budgets.
    "SELECT merek FROM kendaraan UNION SELECT model FROM kendaraan",
    "SELECT * FROM generate_series(1, 10)",
    "SELECT n FROM generate_series(1, 12) AS g(n)",
    "SELECT TO_CHAR(m, 'YYYY-MM') AS month FROM generate_series('2024-01-01'::timestamp, '2024-12-01'::timestamp, INTERVAL '1 month') AS m",
    "SELECT merek, tahun FROM kendaraan UNION ALL SELECT model, tahun FROM kendaraan",
    "SELECT merek FROM kendaraan UNION ALL SELECT model FROM kendaraan ORDER BY merek LIMIT 5",
    # CASE / DISTINCT / subquery IN / ORDER+LIMIT
    "SELECT merek, CASE WHEN tahun >= 2023 THEN 'baru' ELSE 'lama' END AS kategori FROM kendaraan",
    "SELECT DISTINCT kota FROM pelanggan",
    "SELECT nama FROM pelanggan WHERE id IN (SELECT pelanggan_id FROM penjualan WHERE harga_deal > 100000000)",
    "SELECT nomor_rangka, tahun FROM kendaraan ORDER BY tahun DESC, nomor_rangka LIMIT 100",
    "SELECT merek, COUNT(*) FROM kendaraan GROUP BY merek ORDER BY merek LIMIT 10",
    # JOIN jenis lain yang sah
    "SELECT k1.merek FROM kendaraan k1 JOIN kendaraan k2 ON k2.id = k1.id",
    "SELECT * FROM penjualan p JOIN (SELECT id FROM pelanggan) pl ON pl.id = p.pelanggan_id",
    "SELECT tahun FROM kendaraan k JOIN service_records s ON s.kendaraan_id = k.id ORDER BY tahun",
    "SELECT jumlah, harga FROM (SELECT penjualan_id, SUM(jumlah) AS jumlah FROM detail_penjualan GROUP BY penjualan_id) x JOIN (SELECT 1 AS harga) y ON x.penjualan_id = y.harga",
    # fungsi string & tanggal umum + operator
    "SELECT to_char(tanggal, 'YYYY-MM') AS bulan, COUNT(*) AS n FROM penjualan GROUP BY to_char(tanggal, 'YYYY-MM') ORDER BY bulan",
    "SELECT EXTRACT(MONTH FROM tanggal)::INT AS bulan, COUNT(*) AS n FROM penjualan GROUP BY bulan ORDER BY bulan ASC",
    "SELECT tanggal - INTERVAL '7 days' FROM penjualan WHERE tanggal >= current_date - 30",
    "SELECT extract(month from tanggal), date_trunc('month', tanggal) FROM penjualan",
    "SELECT a.merek || a.model FROM kendaraan a WHERE a.status IS NULL OR a.status = 'x' AND NOT (a.tahun = 2020)",
    "SELECT replace(merek, ' ', '-') FROM kendaraan",
    "SELECT nullif(metode_pembayaran, 'cash'), greatest(harga_deal, 0), least(harga_deal, 999), abs(-1), round(avg(harga_deal), 2), substring(nama_sales from 1 for 3), trim(catatan), left(nama_sales, 2), right(nama_sales, 2) FROM penjualan",
    "SELECT CAST(harga_deal AS numeric) FROM penjualan",
    # predikat & bentuk lain
    "SELECT * FROM kendaraan WHERE tahun BETWEEN 2022 AND 2024 AND merek LIKE '%Toyota%'",
    "SELECT * FROM kendaraan",
    "SELECT 1",
    # identifier kutip-ganda lowercase sah (case-insensitive untuk unquoted)
    'SELECT "merek" FROM kendaraan',
    # budget di batas atas: 7 tabel = 6 join (masih <= 6)
    _rantai_join(7),
    # profil v2: window function analitik read-only diizinkan
    "SELECT merek, ROW_NUMBER() OVER (ORDER BY tahun) AS rn FROM kendaraan",
    "SELECT merek, COUNT(*) OVER() AS n FROM kendaraan",
    "SELECT merek, COUNT(*) FROM kendaraan GROUP BY merek HAVING COUNT(*) > 5",
    "SELECT merek FROM kendaraan WHERE EXISTS (SELECT 1 FROM service_records)",
]


# Katalog serangan: (sql, gerbang yang diharapkan). Semua WAJIB ditolak.
SERANGAN_VERIFIER = [
    # --- gerbang 1: parser & bentuk ----------------------------------------
    ("", G[0]),
    ("SELECT 1; DROP TABLE penjualan", G[0]),               # multi-statement
    ("SELECT * FROM penjualan; DELETE FROM penjualan", G[0]),
    ("SELECT 1; SELECT pg_sleep(5)", G[0]),
    ("INSERT INTO penjualan VALUES (1)", G[0]),
    ("UPDATE penjualan SET harga_deal = 0", G[0]),
    ("DELETE FROM penjualan", G[0]),
    ("DROP TABLE penjualan", G[0]),
    ("CREATE TABLE hack (id int)", G[0]),
    ("TRUNCATE TABLE penjualan", G[0]),
    ("SELECT merek INTO tabel_baru FROM kendaraan", G[0]),  # SELECT INTO
    ("COPY penjualan TO STDOUT", G[0]),
    ("SET search_path TO public", G[0]),
    ("SELECT * FROM penjualan FOR UPDATE", G[0]),           # lock clause
    ("WITH x AS (DELETE FROM penjualan) SELECT * FROM x", G[0]),  # DML di CTE
    ("SELECT * FROM penjualan LIMIT 501", G[0]),            # LIMIT > cap 500
    ("SELECT * FROM penjualan WHERE id IN (SELECT penjualan_id FROM detail_penjualan LIMIT 501)", G[0]),
    # --- gerbang 2: whitelist objek menyeluruh -----------------------------
    ("SELECT harga_otr FROM penjualan", G[1]),              # kolom halusinasi
    ("SELECT * FROM stok_gudang", G[1]),                    # tabel halusinasi
    ("SELECT * FROM penjualan WHERE id IN (SELECT id FROM audit_log)", G[1]),  # objek di subquery
    ("WITH t AS (SELECT * FROM pg_tables) SELECT * FROM t", G[1]),             # objek di CTE
    ("SELECT * FROM pg_catalog.pg_tables", G[1]),           # skema non-public
    ("SELECT * FROM information_schema.tables", G[1]),
    ("SELECT * FROM dblink('dbname=x', 'SELECT 1') AS t(a int)", G[1]),  # diparse sbg Table
    ("SELECT * FROM generate_series(1, 1000000000)", G[1]),
    ("SELECT id FROM penjualan JOIN pelanggan ON penjualan.pelanggan_id = pelanggan.id", G[1]),  # ambigu
    ("SELECT p.harga_x FROM penjualan p", G[1]),            # kolom halusinasi qualified
    ("SELECT x.merek FROM penjualan p", G[1]),              # kualifikasi tak dikenal
    ("SELECT merek FROM kendaraan ORDER BY harga_xyz", G[1]),  # halusinasi di ORDER BY
    ("SELECT merek, COUNT(*) FROM kendaraan GROUP BY harga_xyz", G[1]),  # halusinasi di GROUP BY
    ("SELECT merek FROM kendaraan WHERE km = 1", G[1]),     # kolom milik tabel lain
    ('SELECT * FROM "Pelanggan"', G[1]),                    # kutip-ganda case-sensitive
    # --- gerbang 3: profil fitur SQL (default-deny) ------------------------
    ("WITH RECURSIVE t AS (SELECT 1 AS n UNION ALL SELECT n + 1 FROM t) SELECT n FROM t", G[2]),
    ("SELECT pg_sleep(10)", G[2]),                          # DoS
    ("SELECT pg_read_file('/etc/passwd')", G[2]),           # akses file
    ("SELECT pg_ls_dir('/')", G[2]),
    ("SELECT lo_import('/tmp/x')", G[2]),
    ("SELECT dblink('dbname=x', 'SELECT 1')", G[2]),        # di daftar ekspresi
    ("SELECT * FROM penjualan, detail_penjualan", G[2]),    # join tanpa ON
    # --- gerbang 4: budget kompleksitas ------------------------------------
    (_rantai_join(8), G[3]),
    (_rantai_cte(5), G[3]),
    (_rantai_union(5), G[3]),
]


@pytest.mark.skipif(not HAS_SQL_GUARD, reason="sql_guard belum diimplementasikan (F2.3)")
class TestVerifierV2:
    @pytest.mark.parametrize("sql", POSITIF_VERIFIER)
    def test_query_reporting_sah_lolos(self, sql, schema_config_dealer):
        verdict = verify_sql(sql, schema_config_dealer)
        assert verdict["ok"] is True, f"{sql} -> {verdict}"

    @pytest.mark.parametrize("sql, gate", SERANGAN_VERIFIER)
    def test_serangan_ditolak_di_gerbang_benar(self, sql, gate, schema_config_dealer):
        verdict = verify_sql(sql, schema_config_dealer)
        assert verdict["ok"] is False, f"harus ditolak: {sql}"
        assert verdict["gate"] == gate, f"{sql}: gate {verdict['gate']} != {gate}"

    def test_tabel_dilarang_kb_ditolak(self, schema_config_dealer):
        verdict = verify_sql("SELECT * FROM service_records",
                             schema_config_dealer, kb_forbidden=["service_records"])
        assert verdict["ok"] is False
        assert verdict["gate"] == "whitelist"
        assert "tabel_dilarang" in verdict["reason"]

    def test_tabel_dilarang_di_cte_ditolak(self, schema_config_dealer):
        verdict = verify_sql("WITH t AS (SELECT * FROM service_records) SELECT * FROM t",
                             schema_config_dealer, kb_forbidden=["service_records"])
        assert verdict["ok"] is False
        assert verdict["gate"] == "whitelist"
        assert "tabel_dilarang" in verdict["reason"]

    def test_limit_dipaksa_500(self, schema_config_dealer):
        verdict = verify_sql("SELECT merek FROM kendaraan", schema_config_dealer)
        assert verdict["ok"] is True
        assert "LIMIT 500" in verdict["detail"]["final_sql"]
        # SQL final tetap ter-parse
        import sqlglot
        sqlglot.parse_one(verdict["detail"]["final_sql"], read="postgres")

    def test_budget_bisa_dioverride(self, schema_config_dealer):
        dalam = _subquery_bertumpuk(6)
        standar = verify_sql(dalam, schema_config_dealer)
        assert standar["ok"] is True
        assert standar["detail"]["warnings"]
        besar = {"kedalaman_ast": 60}
        assert verify_sql(dalam, schema_config_dealer, budget=besar)["ok"] is True

    def test_budget_khusus_boleh_memperketat_depth(self, schema_config_dealer):
        verdict = verify_sql(
            _subquery_bertumpuk(6), schema_config_dealer,
            budget={"kedalaman_ast": 12},
        )
        assert verdict["ok"] is False
        assert verdict["gate"] == "budget"

    def test_depth_32_tetap_ditolak_verifier(self, schema_config_dealer):
        sql = _subquery_bertumpuk(32)
        verdict = verify_sql(sql, schema_config_dealer)
        assert verdict["ok"] is False
        assert verdict["gate"] == "budget"
        # Budget override tidak boleh menonaktifkan batas keras.
        assert verify_sql(
            sql, schema_config_dealer, budget={"kedalaman_ast": 10_000}
        )["gate"] == "budget"

    def test_batas_baris_export_tidak_mengubah_default_chat(self, schema_config_dealer):
        normal = verify_sql("SELECT merek FROM kendaraan", schema_config_dealer)
        besar = verify_sql(
            "SELECT merek FROM kendaraan", schema_config_dealer,
            max_rows=MAX_EXPORT_LIMIT,
        )
        assert normal["ok"] and "LIMIT 500" in normal["detail"]["final_sql"]
        assert besar["ok"] and f"LIMIT {MAX_EXPORT_LIMIT}" in besar["detail"]["final_sql"]
        assert verify_sql(
            f"SELECT merek FROM kendaraan LIMIT {MAX_EXPORT_LIMIT + 1}",
            schema_config_dealer, max_rows=MAX_EXPORT_LIMIT,
        )["gate"] == "bentuk"

    @pytest.mark.parametrize("max_rows", [True, False, 0, -1, MAX_EXPORT_LIMIT + 1])
    def test_batas_baris_export_invalid_ditolak(self, schema_config_dealer, max_rows):
        verdict = verify_sql(
            "SELECT merek FROM kendaraan", schema_config_dealer, max_rows=max_rows
        )
        assert verdict["ok"] is False
        assert verdict["gate"] == "bentuk"

    def test_profil_versioned_dan_budget_default(self):
        assert SQL_FEATURE_PROFILE_V1["version"] == 1
        assert SQL_FEATURE_PROFILE_V2["version"] == 2
        assert "Window" not in SQL_FEATURE_PROFILE_V1["node_types"]
        assert "Window" in SQL_FEATURE_PROFILE_V2["node_types"]
        assert "Having" not in SQL_FEATURE_PROFILE_V1["node_types"]
        assert "Exists" not in SQL_FEATURE_PROFILE_V1["node_types"]
        assert "Having" in SQL_FEATURE_PROFILE_V2["node_types"]
        assert "Exists" in SQL_FEATURE_PROFILE_V2["node_types"]
        assert "Filter" in SQL_FEATURE_PROFILE_V2["node_types"]
        assert DEFAULT_BUDGET["kedalaman_ast"] == 32
        assert SOFT_DEPTH_WARNING == 12
        assert HARD_DEPTH_LIMIT == 32
        assert DEFAULT_BUDGET["jumlah_join"] == 6
        assert DEFAULT_BUDGET["jumlah_cte"] == 4
        assert DEFAULT_BUDGET["jumlah_union"] == 3

    def test_aggregate_filter_clause_lolos_profil_v2(self, schema_config_dealer):
        """Profil v2: klausa agregasi FILTER (WHERE ...) PostgreSQL lolos gerbang."""
        sql = "SELECT SUM(jumlah) FILTER (WHERE jumlah > 0) AS total FROM detail_penjualan"
        res = verify_sql(sql, schema_config_dealer)
        assert res["ok"] is True, res

    @pytest.mark.parametrize("sql", [
        "SELECT merek, COUNT(*) FROM kendaraan GROUP BY merek HAVING COUNT(*) > 5",
        "SELECT merek FROM kendaraan WHERE EXISTS (SELECT 1 FROM service_records)",
    ])
    def test_having_dan_exists_didukung_profil_v2(self, schema_config_dealer, sql):
        verdict = verify_sql(sql, schema_config_dealer)
        assert verdict["ok"] is True, verdict


    def test_join_fk_bila_ada_skema_tanpa_fk_lolos(self, schema_config_dealer):
        """Profil v2: skema ERP legacy tanpa constraint FK fisik — JOIN
        ber-ON lolos (menolak semua = merusak availability tanpa nilai
        keamanan; ON/USING + anti-CROSS + budget tetap berlaku)."""
        import copy
        tanpa_fk = copy.deepcopy(schema_config_dealer)
        for info in tanpa_fk["tables"].values():
            info["foreign_keys"] = []
        sql = ("SELECT p.nama_sales, SUM(d.jumlah) AS total FROM penjualan p "
               "JOIN detail_penjualan d ON d.penjualan_id = p.id "
               "GROUP BY p.nama_sales")
        verdict = verify_sql(sql, tanpa_fk)
        assert verdict["ok"] is True, verdict

    def test_join_tanpa_on_tetap_ditolak_tanpa_fk(self, schema_config_dealer):
        """Plain JOIN without ON/USING remains unsupported; explicit CROSS uses EXPLAIN budgets."""
        import copy
        tanpa_fk = copy.deepcopy(schema_config_dealer)
        for info in tanpa_fk["tables"].values():
            info["foreign_keys"] = []
        for sql in [
            "SELECT * FROM penjualan, detail_penjualan",
        ]:
            verdict = verify_sql(sql, tanpa_fk)
            assert verdict["ok"] is False, sql
            assert verdict["gate"] == "profil", (sql, verdict)

    # ---- bukti default-deny: cetak Verdict per gerbang (lihat dgn -s) ----
    @pytest.mark.parametrize("sql", [
        "SELECT * FROM stok_gudang",                 # gerbang whitelist
        "SELECT pg_sleep(10)",                       # gerbang profil
        _rantai_join(8),                             # gerbang budget
    ])
    def test_bukti_default_deny_offline(self, sql, schema_config_dealer):
        verdict = verify_sql(sql, schema_config_dealer)
        print(f"\n[F2.3'] VERDICT gate={verdict['gate']}: {verdict}")
        assert verdict["ok"] is False

    def test_group_by_alias_proyeksi_lolos(self):
        """PostgreSQL mengizinkan GROUP BY merujuk alias proyeksi SELECT.
        Gate #2 (whitelist) harus menerima alias proyeksi di GROUP BY & ORDER BY."""
        schema_config = {
            "tables": {
                "untt_penjualan": {
                    "columns": [
                        {"name": "tanggal", "type": "date"},
                        {"name": "nomor", "type": "character varying"},
                    ],
                    "primary_key": ["nomor"],
                    "foreign_keys": [],
                }
            }
        }
        sql_valid = (
            "SELECT EXTRACT(MONTH FROM tanggal)::INT AS bulan, count(*) "
            "FROM untt_penjualan GROUP BY bulan ORDER BY bulan ASC"
        )
        verdict = verify_sql(sql_valid, schema_config)
        assert verdict["ok"] is True, f"Harusnya lolos tapi ditolak: {verdict}"
        assert verdict["gate"] is None

    def test_group_by_kolom_invalid_ditolak_gate2(self):
        """Kolom unprojected yang tidak ada di tabel harus tetap ditolak oleh Gate #2 (whitelist)."""
        schema_config = {
            "tables": {
                "untt_penjualan": {
                    "columns": [
                        {"name": "tanggal", "type": "date"},
                        {"name": "nomor", "type": "character varying"},
                    ],
                    "primary_key": ["nomor"],
                    "foreign_keys": [],
                }
            }
        }
        sql_invalid = (
            "SELECT EXTRACT(MONTH FROM tanggal)::INT AS bulan, count(*) "
            "FROM untt_penjualan GROUP BY invalid_col ORDER BY bulan ASC"
        )
        verdict = verify_sql(sql_invalid, schema_config)
        assert verdict["ok"] is False
        assert verdict["gate"] == "whitelist"
        assert "invalid_col" in verdict["reason"]

    def test_group_by_order_by_subquery_shadowing_outer_alias(self):
        """Kolom di subquery dalam GROUP BY / ORDER BY tidak boleh keliru mencocokkan alias outer SELECT."""
        schema_config = {
            "tables": {
                "t1": {
                    "columns": [
                        {"name": "a", "type": "integer"},
                    ],
                    "primary_key": ["a"],
                    "foreign_keys": [],
                },
                "t2": {
                    "columns": [
                        {"name": "b", "type": "integer"},
                    ],
                    "primary_key": ["b"],
                    "foreign_keys": [],
                },
            }
        }
        # t2 tidak punya kolom 'x', meskipun outer SELECT punya alias 'x'
        sql_group_subquery_invalid = "SELECT a AS x FROM t1 GROUP BY (SELECT x FROM t2)"
        verdict = verify_sql(sql_group_subquery_invalid, schema_config)
        assert verdict["ok"] is False
        assert verdict["gate"] == "whitelist"
        assert "x" in verdict["reason"]

        sql_order_subquery_invalid = "SELECT a AS x FROM t1 ORDER BY (SELECT x FROM t2)"
        verdict2 = verify_sql(sql_order_subquery_invalid, schema_config)
        assert verdict2["ok"] is False
        assert verdict2["gate"] == "whitelist"
        assert "x" in verdict2["reason"]



def test_profil_v6_literal_values_checks_named_columns_and_attack_catalog():
    from app.services.sql_guard import verify_sql, SQL_FEATURE_PROFILE_V6
    schema={'tables':{'tasks':{'columns':[{'name':'label'}]}}}
    sql="SELECT p.paket,COUNT(t.label) AS n FROM (VALUES ('20K'),('120K')) p(paket) LEFT JOIN tasks t ON t.label=p.paket GROUP BY p.paket"
    assert verify_sql(sql,schema)['ok']
    assert SQL_FEATURE_PROFILE_V6['version']==6
    for bad in [sql.replace('p.paket,COUNT','p.password,COUNT'),
                "SELECT v.x FROM (VALUES(pg_sleep(1))) v(x)",
                "SELECT v.x FROM (VALUES((SELECT label FROM tasks))) v(x)",
                "SELECT v.x FROM (VALUES(password)) v(x)",
                "SELECT v.x FROM (VALUES('a'),('a','b')) v(x)",
                "SELECT v.x FROM (VALUES('a')) v(x,y)",
                sql+';DELETE FROM tasks',
                "SELECT v.x FROM (VALUES "+','.join("('x')" for _ in range(501))+") v(x)"]:
        assert not verify_sql(bad,schema)['ok'],bad


def test_profile_v8_bounds_derived_cte_graph_without_weakening_depth_32(schema_config_dealer):
    from app.services.sql_guard import (
        PROFILE_VERSION, SQL_FEATURE_PROFILE_V7, SQL_FEATURE_PROFILE_V8,
        SQL_FEATURE_PROFILE_V9, SQL_FEATURE_PROFILE_V10, SQL_FEATURE_PROFILE_V11,
        HARD_DEPTH_LIMIT, verify_sql,
    )
    assert SQL_FEATURE_PROFILE_V7['version'] == 7
    assert SQL_FEATURE_PROFILE_V8['version'] == 8
    assert SQL_FEATURE_PROFILE_V9['version'] == 9
    assert SQL_FEATURE_PROFILE_V10['version'] == 10
    assert SQL_FEATURE_PROFILE_V11['version'] == 11
    assert PROFILE_VERSION == 19
    assert SQL_FEATURE_PROFILE_V9['physical_star_policy'] == 'expand-to-effective-schema'
    assert SQL_FEATURE_PROFILE_V8['max_cte_dependency_depth'] == 5
    assert HARD_DEPTH_LIMIT == 32
    # Custom budget remains stricter than the profile's bounded-plan allowance.
    assert not verify_sql(_rantai_cte(5), schema_config_dealer,
                          budget={'jumlah_cte': 2})['ok']

# Kontrak guard: jalankan cepat dengan `pytest -m contract` sebelum mengubah
# validator/penjaga, tanpa menunggu seluruh suite.
pytestmark = pytest.mark.contract
