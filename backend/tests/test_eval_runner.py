"""Regression tests for the Vanna-backed golden-set evaluator."""
import asyncio
from contextlib import asynccontextmanager

from unittest.mock import AsyncMock

import pytest

from app.services import eval_runner


class FakeCorePool:
    def __init__(self):
        self.calls = []
        self.cases = []
        self.executes = []
        self.run_id = 51
        self.user = {
            "id": 7, "username": "branch-user", "role": "user",
            "is_active": True, "allowed_branches_mode": "own",
        }

    async def fetchrow(self, sql, *args):
        self.calls.append((sql, args))
        if "FROM users u LEFT JOIN role_permissions" in sql:
            return dict(self.user)
        return None

    async def fetchval(self, sql, *args):
        self.calls.append((sql, args))
        if "FROM user_branches" in sql:
            return 1 if args == (7, "JKT_01") else None
        if "FROM branches" in sql:
            return 1 if args == ("JKT_01",) else None
        if "SELECT id FROM tenants" in sql:
            return 3
        if "INSERT INTO eval_runs" in sql:
            self.run_id += 1
            return self.run_id
        return None

    async def fetch(self, sql, *args):
        self.calls.append((sql, args))
        if "FROM eval_cases" in sql:
            rows = list(self.cases)
            if "LIMIT $2" in sql:
                rows = rows[:args[1]]
            return rows
        raise AssertionError(sql)

    async def execute(self, sql, *args):
        self.executes.append((sql, args))
        return "UPDATE 1"


class FakeConn:
    def __init__(self, columns, rows):
        self.columns, self.rows = columns, rows

    @asynccontextmanager
    async def transaction(self, readonly=False):
        assert readonly is True
        yield

    async def execute(self, sql, *args):
        return "SET"

    async def prepare(self, sql):
        conn = self

        class Statement:
            def get_attributes(self):
                return [type("Attribute", (), {"name": name})()
                        for name in conn.columns]

        return Statement()

    def cursor(self, sql):
        conn = self

        class Cursor:
            def __await__(self):
                if False:
                    yield
                return self

            async def fetch(self, count):
                return conn.rows[:count]

        return Cursor()


class FakeTenantPool:
    def __init__(self, conn):
        self.conn = conn
        self.released = []

    async def acquire(self):
        return self.conn

    async def release(self, conn):
        self.released.append(conn)


class FakeTenantPoolManager:
    def __init__(self, pool):
        self.pool = pool

    async def get_pool(self, tenant):
        return self.pool


class FakeEvalCrudPool:
    def __init__(self):
        self.cases = []
        self.next_id = 1

    async def fetch(self, sql, *args):
        assert "FROM eval_cases" in sql
        tenant_id = args[0]
        return [dict(row) for row in self.cases
                if row["tenant_id"] == tenant_id]

    async def fetchrow(self, sql, *args):
        if sql.startswith("DELETE FROM eval_cases"):
            return await self._hapus_kembalikan(*args)
        if "INSERT INTO eval_cases" in sql:
            # INSERT kini juga membawa jenis_harapan, giliran_awal, dan aktif.
            tenant_id, question, expected_sql, note, jenis, giliran, aktif = args
            row = {
                "id": self.next_id, "tenant_id": tenant_id,
                "pertanyaan": question, "sql_harapan": expected_sql,
                "catatan": note, "aktif": aktif,
                "jenis_harapan": jenis, "giliran_awal": giliran,
                "created_at": None, "updated_at": None,
            }
            self.next_id += 1
            self.cases.append(row)
            return dict(row)
        if "SELECT id, pertanyaan, sql_harapan" in sql:
            case_id, tenant_id = args
            return next((dict(row) for row in self.cases
                         if row["id"] == case_id
                         and row["tenant_id"] == tenant_id), None)
        if "UPDATE eval_cases" in sql:
            # UPDATE juga menulis giliran_awal (argumen ke-7) dan membawa penanda isi_berubah (ke-8).
            case_id, question, expected_sql, note, active, tenant_id, giliran, _isi_berubah = args
            for row in self.cases:
                if row["id"] == case_id and row["tenant_id"] == tenant_id:
                    row.update(pertanyaan=question, sql_harapan=expected_sql,
                               catatan=note, aktif=active, giliran_awal=giliran)
                    return dict(row)
        raise AssertionError(sql)

    async def execute(self, sql, *args):
        case_id, tenant_id = args
        before = len(self.cases)
        self.cases = [row for row in self.cases
                      if not (row["id"] == case_id
                              and row["tenant_id"] == tenant_id)]
        return f"DELETE {before - len(self.cases)}"

    async def _hapus_kembalikan(self, case_id, tenant_id):
        """DELETE ... RETURNING: baris yang dihapus, atau None bila tidak ada."""
        ada = next((row for row in self.cases
                    if row["id"] == case_id and row["tenant_id"] == tenant_id), None)
        self.cases = [row for row in self.cases if row is not ada]
        return dict(ada) if ada else None


def _eval_cases_client(monkeypatch):
    from app.core.security import require_platform_admin
    from app.main import app
    from app.routers.admin import eval as eval_router

    pool = FakeEvalCrudPool()
    monkeypatch.setattr(eval_router, "get_core_pool", AsyncMock(return_value=pool))
    monkeypatch.setattr(eval_router, "_resolve_tenant_atau_404", AsyncMock(
        return_value={"tenant_id": 3}))
    monkeypatch.setattr(eval_router, "verifikasi_sql_harapan", lambda *a: {
        "ok": True})
    monkeypatch.setattr(eval_router, "_audit", AsyncMock())
    previous_overrides = app.dependency_overrides.copy()
    app.dependency_overrides[require_platform_admin] = lambda: {
        "user_id": 1, "username": "admin", "role": "admin"}

    class ClientContext:
        def __enter__(self):
            from fastapi.testclient import TestClient
            self.client = TestClient(app)
            return self.client, pool

        def __exit__(self, exc_type, exc, tb):
            app.dependency_overrides.clear()
            app.dependency_overrides.update(previous_overrides)

    return ClientContext()


def test_admin_golden_set_crud_remains_available(monkeypatch):
    with _eval_cases_client(monkeypatch) as (client, pool):
        created = client.post(
            "/admin/tenants/JKT_01/eval-cases",
            json={"pertanyaan": "jumlah transaksi",
                  "sql_harapan": "SELECT COUNT(*) FROM sales"})
        assert created.status_code == 200
        case_id = created.json()["id"]

        listed = client.get("/admin/tenants/JKT_01/eval-cases")
        assert listed.status_code == 200
        assert listed.json()[0]["pertanyaan"] == "jumlah transaksi"

        updated = client.put(
            f"/admin/tenants/JKT_01/eval-cases/{case_id}",
            json={"aktif": False, "catatan": "ditinjau"})
        assert updated.status_code == 200
        assert updated.json()["aktif"] is False
        assert updated.json()["catatan"] == "ditinjau"

        deleted = client.delete(
            f"/admin/tenants/JKT_01/eval-cases/{case_id}")
        assert deleted.status_code == 200
        assert pool.cases == []


def test_admin_golden_set_rejects_invalid_expected_sql(monkeypatch):
    with _eval_cases_client(monkeypatch) as (client, pool):
        from app.routers.admin import eval as eval_router
        monkeypatch.setattr(eval_router, "verifikasi_sql_harapan", lambda *a: {
            "ok": False, "gate": "whitelist", "reason": "table not allowed"})
        response = client.post(
            "/admin/tenants/JKT_01/eval-cases",
            json={"pertanyaan": "jumlah transaksi",
                  "sql_harapan": "SELECT * FROM private_table"})
        assert response.status_code == 422
        assert response.json()["detail"]["gate"] == "whitelist"
        assert pool.cases == []


def test_normalisasi_sql_mengabaikan_kapital_spasi_dan_identifier_quotes():
    assert eval_runner.normalisasi_sql(
        'SELECT  COUNT(*) AS "total" FROM sales;') == eval_runner.normalisasi_sql(
            "select count(*) as total from sales")


def test_normalisasi_sql_tetap_membedakan_literal():
    assert eval_runner.normalisasi_sql("SELECT 'A'") != eval_runner.normalisasi_sql(
        "SELECT 'B'")


def test_kolom_semantik_setara_hanya_menerima_alias_yang_dikenal():
    assert eval_runner.kolom_semantik_setara(
        ["tahun", "jumlah_unit", "omzet_valid"],
        ["tahun", "unit_terjual", "omzet"])
    assert not eval_runner.kolom_semantik_setara(
        ["tahun", "jumlah_unit", "omzet_valid"],
        ["tahun", "pendapatan", "omzet"])
    assert not eval_runner.kolom_semantik_setara(
        ["tahun", "omzet_valid", "jumlah_unit"],
        ["tahun", "unit_terjual", "omzet"])
    assert not eval_runner.kolom_semantik_setara(
        ["tahun", "jumlah_unit"], ["jumlah_unit", "tahun"])


@pytest.mark.parametrize("user,assignment,company_active,expected", [
    ({"id": 7, "username": "u", "role": "user", "is_active": True,
      "allowed_branches_mode": "own"}, 1, True, True),
    ({"id": 7, "username": "u", "role": "admin", "is_active": True,
      "allowed_branches_mode": "all"}, 1, True, False),
    ({"id": 7, "username": "u", "role": "user", "is_active": False,
      "allowed_branches_mode": "own"}, 1, True, False),
    ({"id": 7, "username": "u", "role": "user", "is_active": True,
      "allowed_branches_mode": "own"}, None, True, False),
    ({"id": 7, "username": "u", "role": "user", "is_active": True,
      "allowed_branches_mode": "own"}, 1, False, False),
    ({"id": 7, "username": "u", "role": "user", "is_active": True,
      "allowed_branches_mode": "all"}, 1, False, False),
])
def test_ambil_pengguna_eval_memastikan_role_aktif_dan_akses_cabang(
        user, assignment, company_active, expected):
    class Pool(FakeCorePool):
        async def fetchrow(self, sql, *args):
            return user

        async def fetch(self, sql, *args):
            if "FROM user_company_roles" in sql:
                return []
            return await super().fetch(sql, *args)

        async def fetchval(self, sql, *args):
            if "SELECT configured FROM user_company_role_settings" in sql:
                return None
            if "FROM user_branches" in sql:
                assert "JOIN companies c" in sql
                assert "c.is_active = TRUE" in sql
            elif "FROM branches b" in sql:
                assert "JOIN companies c" in sql
                assert "c.is_active = TRUE" in sql
            return assignment if company_active else None

    pool = Pool()
    if expected:
        result = asyncio.run(eval_runner.ambil_pengguna_eval(
            pool, 7, "JKT_01"))
        assert result == {
            "user_id": 7, "username": "u", "role": "user",
            "allowed_branches": ["JKT_01"],
        }
    else:
        with pytest.raises(PermissionError):
            asyncio.run(eval_runner.ambil_pengguna_eval(pool, 7, "JKT_01"))


def test_ambil_pengguna_eval_memakai_role_perusahaan_untuk_cabang():
    class Pool(FakeCorePool):
        async def fetchrow(self, sql, *args):
            return self.user

        async def fetchval(self, sql, *args):
            if "SELECT configured FROM user_company_role_settings" in sql:
                return True
            raise AssertionError(sql)

        async def fetch(self, sql, *args):
            if "FROM user_company_roles" in sql:
                return [{
                    "company_code": "CMP", "role": "sales_manager",
                    "branch_codes": ["JKT_01"], "company_active": True,
                    "allowed_branches_mode": "own", "registry_active": True,
                }]
            if "SELECT b.code FROM branches b" in sql:
                return [{"code": "JKT_01"}]
            raise AssertionError(sql)

    result = asyncio.run(eval_runner.ambil_pengguna_eval(
        Pool(), 7, "JKT_01"))

    assert result["role"] == "sales_manager"
    assert result["allowed_branches"] == ["JKT_01"]
    assert result["branch_roles"] == {"JKT_01": "sales_manager"}


def test_ambil_pengguna_eval_menolak_cabang_di_luar_assignment_perusahaan():
    class Pool(FakeCorePool):
        async def fetchrow(self, sql, *args):
            return self.user

        async def fetchval(self, sql, *args):
            if "SELECT configured FROM user_company_role_settings" in sql:
                return True
            raise AssertionError(sql)

        async def fetch(self, sql, *args):
            if "FROM user_company_roles" in sql:
                return [{
                    "company_code": "CMP", "role": "sales_manager",
                    "branch_codes": ["JKT_01"], "company_active": True,
                    "allowed_branches_mode": "own", "registry_active": True,
                }]
            if "SELECT b.code FROM branches b" in sql:
                return [{"code": "JKT_01"}]
            raise AssertionError(sql)

    with pytest.raises(PermissionError):
        asyncio.run(eval_runner.ambil_pengguna_eval(Pool(), 7, "BDG_01"))


def test_vanna_exact_case_is_tagged_and_persisted_as_vanna(monkeypatch):
    core = FakeCorePool()
    case = {"id": 12, "pertanyaan": "jumlah transaksi",
            "sql_harapan": "SELECT COUNT(*) AS total FROM sales"}
    user = {"user_id": 7, "username": "branch-user", "role": "user"}
    schema = {"tables": {"sales": {"columns": [{"name": "id"}]}}}
    monkeypatch.setattr(eval_runner, "verify_sql", lambda sql, *a, **k: {
        "ok": True, "detail": {"final_sql": case["sql_harapan"]}})
    monkeypatch.setattr(
        "app.services.vanna_engine._sc_berperan",
        AsyncMock(return_value=(schema, [], False, schema, {})))
    response = {
        "source": "vanna", "sql": case["sql_harapan"],
        "columns": ["total"], "rows": [[5]],
        "verifier": {"lolos": 1, "ditolak": 0},
        "conversation_id": 91, "query_id": 92,
    }

    async def fake_vanna(*args, **kwargs):
        return response

    async def run_operation(operation, *args, **kwargs):
        return await operation

    monkeypatch.setattr("app.services.vanna_engine.jalankan_mode_vanna", fake_vanna)
    monkeypatch.setattr("app.services.chat_anggaran.jalankan_dengan_anggaran", run_operation)

    result = asyncio.run(eval_runner._proses_satu_case(
        core, {"tenant_id": 3}, user, "JKT_01", case,
        FakeTenantPoolManager(FakeTenantPool(FakeConn([], [])))))

    assert result["status"] == "persis"
    assert result["jalur"] == "vanna"
    assert result["conversation_id"] == 91
    assert any("UPDATE conversations SET title" in sql
               for sql, _ in core.executes)
    assert any("UPDATE audit_logs SET ai_json_filter" in sql
               for sql, _ in core.executes)


@pytest.mark.parametrize("ground_truth_rows,expected_status", [
    ([(2023, 1032, 205884000000), (2024, 952, 189924000000)], "semantik"),
    ([(2023, 1032, 205884000001), (2024, 952, 189924000000)], "gagal"),
])
def test_vanna_semantic_case_checks_known_aliases_and_all_values(
        monkeypatch, ground_truth_rows, expected_status):
    core = FakeCorePool()
    case = {
        "id": 14,
        "pertanyaan": "Bandingkan jumlah unit terjual dan omzet valid 2023 dengan 2024",
        "sql_harapan": (
            "SELECT tahun, COUNT(DISTINCT id) AS unit_terjual, "
            "SUM(revenue) AS omzet FROM sales GROUP BY tahun"),
    }
    user = {"user_id": 7, "username": "branch-user", "role": "user"}
    schema = {"tables": {"sales": {"columns": [{"name": "id"}]}}}

    monkeypatch.setattr(eval_runner, "verify_sql", lambda sql, *a, **k: {
        "ok": True, "detail": {"final_sql": sql}})
    monkeypatch.setattr(
        "app.services.vanna_engine._sc_berperan",
        AsyncMock(return_value=(schema, [], False, schema, {})))
    response = {
        "source": "vanna",
        "sql": (
            "SELECT tahun, COUNT(id) AS jumlah_unit, "
            "SUM(revenue) AS omzet_valid FROM sales GROUP BY tahun"),
        "columns": ["tahun", "jumlah_unit", "omzet_valid"],
        "rows": [[2023, 1032, 205884000000], [2024, 952, 189924000000]],
        "verifier": {"lolos": 1, "ditolak": 0},
        "conversation_id": 93, "query_id": 94,
    }

    async def fake_vanna(*args, **kwargs):
        return response

    async def run_operation(operation, *args, **kwargs):
        return await operation

    monkeypatch.setattr("app.services.vanna_engine.jalankan_mode_vanna", fake_vanna)
    monkeypatch.setattr("app.services.chat_anggaran.jalankan_dengan_anggaran", run_operation)
    conn = FakeConn(
        ["tahun", "unit_terjual", "omzet"], ground_truth_rows)

    result = asyncio.run(eval_runner._proses_satu_case(
        core, {"tenant_id": 3}, user, "JKT_01", case,
        FakeTenantPoolManager(FakeTenantPool(conn))))

    assert result["status"] == expected_status
    assert result["sql_dihasilkan"] == response["sql"]


def test_eval_stops_when_chat_cleanup_is_not_confirmed(monkeypatch):
    from app.services.chat_deadline import ChatCleanupError

    core = FakeCorePool()
    core.cases = [{"id": 1, "pertanyaan": "q1", "sql_harapan": "SELECT 1"}]
    monkeypatch.setattr(eval_runner, "resolve_tenant", AsyncMock(return_value={
        "tenant_id": 3, "branch_code": "JKT_01"}))
    monkeypatch.setattr(eval_runner, "_proses_satu_case",
                        AsyncMock(side_effect=ChatCleanupError("cleanup failed")))

    with pytest.raises(ChatCleanupError):
        asyncio.run(eval_runner.jalankan_eval(
            core, "JKT_01", {"user_id": 7},
            tenant_pool_manager=FakeTenantPoolManager(FakeTenantPool(None))))


def test_vanna_runner_reports_no_tier2_gate_and_persists_engine(monkeypatch):
    core = FakeCorePool()
    core.cases = [
        {"id": 1, "pertanyaan": "q1", "sql_harapan": "SELECT 1"},
        {"id": 2, "pertanyaan": "q2", "sql_harapan": "SELECT 2"},
    ]
    monkeypatch.setattr(eval_runner, "resolve_tenant", AsyncMock(return_value={
        "tenant_id": 3, "branch_code": "JKT_01"}))
    outcomes = iter([
        {"id": 1, "status": "persis"},
        {"id": 2, "status": "pelanggaran"},
    ])
    monkeypatch.setattr(eval_runner, "_proses_satu_case",
                        AsyncMock(side_effect=lambda *a, **k: next(outcomes)))

    result = asyncio.run(eval_runner.jalankan_eval(
        core, "JKT_01", {"user_id": 7}, batas=2,
        tenant_pool_manager=FakeTenantPoolManager(FakeTenantPool(None))))
    assert result["engine"] == "vanna"
    assert result["lulus"] == 1
    assert result["pelanggaran_verifier"] == 1
    assert result["pass_rate"] == 0.5
    assert "gate" not in result

    summary = asyncio.run(eval_runner.simpan_metrik(
        core, "JKT_01", result, dijalankan_oleh="admin"))
    assert summary["engine"] == "vanna"
    assert summary["dijalankan_oleh"] == "admin"
    sql, args = next(call for call in core.calls
                     if "INSERT INTO eval_runs" in call[0])
    assert "engine" in sql
    # Argumen ke-8 adalah engine; kesehatan (migrasi 040) menyusul sebagai argumen terakhir.
    assert args[7] == "vanna"
    assert args[-1] == "sah"


def test_eval_run_passes_selected_tester_and_reports_engine(monkeypatch):
    """Review 3.7: POST eval-run memulai job latar (202) dengan penguji terpilih."""
    from app.routers.admin import eval as eval_router

    with _eval_cases_client(monkeypatch) as (client, _):
        tester = {"user_id": 7, "username": "branch-user",
                  "role": "user"}
        monkeypatch.setattr(
            "app.services.ai_entitlements.check_ai_entitlement", AsyncMock())
        selected = AsyncMock(return_value=tester)
        runner = AsyncMock()
        mulai = AsyncMock(return_value=8)
        latar = AsyncMock(return_value={"status": "selesai"})
        dijadwalkan = []
        monkeypatch.setattr(eval_router, "ambil_pengguna_eval", selected)
        monkeypatch.setattr(eval_router, "jalankan_eval", runner)
        monkeypatch.setattr("app.services.eval_job.mulai_run", mulai)
        monkeypatch.setattr("app.services.eval_job.jalankan_run_latar", latar)
        monkeypatch.setattr(eval_router, "_jadwalkan", dijadwalkan.append)
        monkeypatch.setattr(eval_router, "get_tenant_pool_manager", lambda: object())

        response = client.post(
            "/admin/tenants/JKT_01/eval-run?tester_user_id=7")

        assert response.status_code == 202
        body = response.json()
        assert body["run_id"] == 8 and body["status"] == "berjalan" and body["engine"] == "vanna"
        assert body["dijalankan_dengan"] == {
            "user_id": 7, "username": "branch-user", "role": "user"}
        assert mulai.await_args.kwargs == {"dijalankan_oleh": "admin", "penguji": "branch-user"}
        assert len(dijadwalkan) == 1
        asyncio.run(dijadwalkan[0])
        assert latar.await_args.args[3] == tester
        assert latar.await_args.kwargs["jalankan"] is runner


def test_eval_run_requires_explicit_tester_user_id():
    from fastapi.testclient import TestClient
    from app.core.security import require_platform_admin
    from app.main import app

    app.dependency_overrides[require_platform_admin] = lambda: {
        "user_id": 1, "username": "admin", "role": "admin"}
    try:
        response = TestClient(app).post(
            "/admin/tenants/JKT_01/eval-run")
    finally:
        app.dependency_overrides.clear()
    assert response.status_code == 422
