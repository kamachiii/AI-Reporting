"""Test role_guard Fase C (komposisi izin tanpa DB nyata)."""
import pytest
from unittest.mock import AsyncMock

from app.services.role_guard import (
    BISNIS_ROLES,
    CHAT_ROLES,
    RoleDitolak,
    RolePermissionUnavailable,
    ambil_izin_role,
    sql_ditolak_hanya_oleh_scope_role,
    bisnis_role_user,
    komposisikan_izin,
    perluas_denied,
    saring_konteks_untuk_role,
)

SKEMA = {
    "untt_penjualan": ["nomor", "hjunit", "hjpokok", "hjakhir"],
    "untt_pesanankendaraan": ["nomor", "dp"],
    "srvt_wo": ["nomor", "totalestimasibiaya"],
    "glbm_customer": ["nama", "alamat", "hp"],
}


def test_konstanta_role():
    assert len(BISNIS_ROLES) == 7
    assert "sales_manager" in BISNIS_ROLES
    assert "admin" not in BISNIS_ROLES
    assert "user" in CHAT_ROLES and "admin" not in CHAT_ROLES


def test_bisnis_role_user():
    assert bisnis_role_user({"role": "sales_manager"}) == "sales_manager"
    assert bisnis_role_user({"role": "user"}) is None
    assert bisnis_role_user({"role": "admin"}) is None
    # Role tak dikenal diperlakukan scoped; autentikasi harus menolaknya
    # jika belum terdaftar, tidak pernah memberi skema tenant penuh.
    assert bisnis_role_user({"role": "superhero"}) == "superhero"
    assert bisnis_role_user({}) is None
    assert bisnis_role_user(None) is None


@pytest.mark.anyio
async def test_ambil_izin_role():
    class PoolAda:
        async def fetchrow(self, q, *a):
            return {"permission_mode": "allow",
                    "allowed_tables": ["untt_penjualan"], "denied_tables": [],
                    "denied_columns": ["untt_penjualan.hjpokok"],
                    "allowed_branches_mode": "own"}

    class PoolKosong:
        async def fetchrow(self, q, *a):
            return None

    class PoolRusak:
        async def fetchrow(self, q, *a):
            raise RuntimeError("db mati")

    class PoolKonfigurasiRusak:
        async def fetchrow(self, q, *a):
            return {"permission_mode": "allow",
                    "allowed_tables": "untt_penjualan", "denied_tables": [],
                    "denied_columns": [], "allowed_branches_mode": "own"}

    izin = await ambil_izin_role(PoolAda(), "sales_manager")
    assert izin["allowed_tables"] == ["untt_penjualan"]
    assert izin["allowed_branches_mode"] == "own"
    # Role non-bisnis tetap tanpa pembatasan role bisnis.
    assert await ambil_izin_role(PoolAda(), "user") is None
    assert await ambil_izin_role(PoolAda(), "admin") is None
    with pytest.raises(RolePermissionUnavailable) as missing:
        await ambil_izin_role(PoolKosong(), "sales_manager")
    assert missing.value.reason_code == "permission_row_missing"
    with pytest.raises(RolePermissionUnavailable) as unreadable:
        await ambil_izin_role(PoolRusak(), "sales_manager")
    assert unreadable.value.reason_code == "permission_read_failed"
    with pytest.raises(RolePermissionUnavailable) as invalid:
        await ambil_izin_role(PoolKonfigurasiRusak(), "sales_manager")
    assert invalid.value.reason_code == "permission_config_invalid"


@pytest.mark.anyio
async def test_custom_role_wajib_mapping_database_eksplisit():
    class PoolCustom:
        async def fetchrow(self, query, *args):
            if "role_source_permissions" in query:
                if args[1] == 12:
                    return {"permission_mode": "allow",
                            "allowed_tables": ["sales_header"],
                            "denied_tables": [],
                            "denied_columns": ["sales_header.cost"]}
                return None
            return {"permission_mode": "allow", "allowed_tables": [],
                    "denied_tables": [], "denied_columns": [],
                    "allowed_branches_mode": "own",
                    "requires_source_mapping": True}

    pool = PoolCustom()
    pending = await ambil_izin_role(pool, "regional_analyst")
    assert pending["mapping_pending"] is True
    assert pending["allowed_tables"] == []
    # K4 (2026-12-02): tanpa aturan sumber -> default tolak, bukan unrestricted.
    tanpa_aturan = await ambil_izin_role(pool, "regional_analyst", 13)
    assert tanpa_aturan["mapping_missing"] is True
    assert tanpa_aturan["permission_mode"] == "allow"
    assert tanpa_aturan["allowed_tables"] == []
    with pytest.raises(RoleDitolak):
        komposisikan_izin([], [], tanpa_aturan, {"sales_header": ["id"]})
    permission = await ambil_izin_role(pool, "regional_analyst", 12)
    assert permission["allowed_tables"] == ["sales_header"]
    assert permission["denied_columns"] == ["sales_header.cost"]


def test_perluas_denied():
    out = perluas_denied(
        ["untt_penjualan.hjpokok", "untt_*", "srvt_takada_*", ""],
        SKEMA)
    assert "untt_penjualan.hjpokok" in out
    # untt_* mencakup SEMUA kolom untt_* (duplikat hjpokok boleh ganda)
    assert "untt_penjualan.hjakhir" in out
    assert "untt_pesanankendaraan.dp" in out
    assert not any(x.startswith("srvt_wo.") for x in out)
    assert not any("takada" in x for x in out)
    assert "" not in out


def test_komposisi_tanpa_role_paritas():
    d, k, b = komposisikan_izin(["untt_penjualan"], ["a.b"], None, SKEMA)
    assert (d, k, b) == (["untt_penjualan"], ["a.b"], False)


def test_komposisi_irisan_kb_dan_role():
    role = {"allowed_tables": ["untt_penjualan", "srvt_wo"],
            "denied_columns": ["untt_penjualan.hjpokok"],
            "allowed_branches_mode": "own"}
    d, k, b = komposisikan_izin(["untt_penjualan", "glbm_customer"],
                                ["glbm_customer.hp"], role, SKEMA)
    assert d == ["untt_penjualan"]
    assert b is True
    assert "glbm_customer.hp" in k
    assert "untt_penjualan.hjpokok" in k


def test_komposisi_kb_kosong_pakai_role():
    role = {"allowed_tables": ["srvt_wo", "tabel_halusinasi"],
            "denied_columns": [], "allowed_branches_mode": "own"}
    d, k, b = komposisikan_izin([], [], role, SKEMA)
    # unknown-name dibuang di komposisi (fail-closed nyaring), sisanya jalan
    assert d == ["srvt_wo"]
    assert b is True


def test_komposisi_role_kosong_ditolak():
    role = {"allowed_tables": [], "denied_columns": [],
            "allowed_branches_mode": "own"}
    with pytest.raises(RoleDitolak):
        komposisikan_izin([], [], role, SKEMA)


def test_komposisi_role_tak_cocok_skema_ditolak():
    role = {"permission_mode": "allow", "allowed_tables": ["tabel_halusinasi"],
            "denied_tables": [], "denied_columns": [], "allowed_branches_mode": "own"}
    with pytest.raises(RoleDitolak):
        komposisikan_izin([], [], role, SKEMA)


def test_komposisi_mode_unrestricted_memakai_semua_tabel():
    role = {"permission_mode": "unrestricted", "allowed_tables": [],
            "denied_tables": [], "denied_columns": []}
    allowed, denied, restricted = komposisikan_izin([], [], role, SKEMA)
    assert allowed == sorted(SKEMA)
    assert denied == []
    assert restricted is True


def test_komposisi_mode_allow_hanya_memakai_tabel_terpilih():
    role = {"permission_mode": "allow", "allowed_tables": ["srvt_wo"],
            "denied_tables": [], "denied_columns": []}
    allowed, _, _ = komposisikan_izin([], [], role, SKEMA)
    assert allowed == ["srvt_wo"]


def test_komposisi_mode_deny_membuang_tabel_terpilih():
    role = {"permission_mode": "deny", "allowed_tables": [],
            "denied_tables": ["glbm_customer"], "denied_columns": []}
    allowed, _, _ = komposisikan_izin([], [], role, SKEMA)
    assert allowed == sorted(set(SKEMA) - {"glbm_customer"})


def test_mode_allowlist_kb_hanya_mempersempit_role():
    role = {"permission_mode": "deny", "allowed_tables": [],
            "denied_tables": ["glbm_customer"], "denied_columns": []}
    allowed, _, _ = komposisikan_izin(
        ["glbm_customer", "srvt_wo"], [], role, SKEMA)
    assert allowed == ["srvt_wo"]


def test_role_scope_violation_dibedakan_dari_tabel_tidak_dikenal():
    from app.services.chat_pipeline import _siapkan_skema_efektif

    full = {"tables": {
        "untt_penjualan": {"columns": [{"name": "nomor"}]},
        "srvt_wo": {"columns": [{"name": "nomor"}]},
    }}
    role_schema, _ = _siapkan_skema_efektif(
        full, [], ["untt_penjualan"], [])
    assert sql_ditolak_hanya_oleh_scope_role(
        "SELECT nomor FROM srvt_wo LIMIT 10", role_schema, full)
    assert not sql_ditolak_hanya_oleh_scope_role(
        "SELECT nomor FROM tabel_tidak_ada LIMIT 10", role_schema, full)


CTX_CAMPUR = (
    "Table untt_penjualan columns: nomor, hjakhir.\n\n"
    "Table srvt_wo columns: nomor, totalestimasibiaya.\n\n"
    "Example question: wo hari ini\nExample SQL: SELECT nomor FROM srvt_wo.\n\n"
    "Gunakan tabel untt_penjualan untuk omzet."
)


def test_saring_buang_ddl_dan_contoh_terlarang():
    out = saring_konteks_untuk_role(
        CTX_CAMPUR, {"untt_penjualan"},
        {"untt_penjualan", "srvt_wo"})
    assert "untt_penjualan" in out
    assert "srvt_wo" not in out
    assert "Example SQL" not in out


def test_saring_tanpa_batas_paritas():
    assert saring_konteks_untuk_role(
        CTX_CAMPUR, {"untt_penjualan", "srvt_wo"},
        {"untt_penjualan", "srvt_wo"}) == CTX_CAMPUR
    assert saring_konteks_untuk_role("", {"a"}, {"a", "b"}) == ""


def test_saring_header_case_insensitive():
    teks = "TABLE SRVT_WO COLUMNS: nomor.\n\nTable untt_penjualan columns: nomor."
    out = saring_konteks_untuk_role(
        teks, {"untt_penjualan"}, {"untt_penjualan", "srvt_wo"})
    assert "SRVT_WO" not in out
    assert "untt_penjualan" in out


BESAR = {"tables": {
    f"tabel_{index}": {"columns": [{"name": "id"}]}
    for index in range(200)
}}


def test_skema_besar_tanpa_scope_role_tetap_ditolak():
    from app.services.chat_pipeline import VerifierDitolak, _siapkan_skema_efektif

    with pytest.raises(VerifierDitolak) as error:
        _siapkan_skema_efektif(BESAR, [], [], [])
    assert error.value.verdict["gate"] == "skema"


def test_skema_besar_diizinkan_setelah_scope_role_diverifikasi():
    from app.services.chat_pipeline import _siapkan_skema_efektif

    role = {"permission_mode": "unrestricted", "allowed_tables": [],
            "denied_tables": [], "denied_columns": []}
    allowed, denied, restricted = komposisikan_izin([], [], role, BESAR["tables"])
    assert restricted is True and denied == []
    schema, _ = _siapkan_skema_efektif(
        BESAR, [], allowed, denied, allow_large_schema=True)
    assert set(schema["tables"]) == set(BESAR["tables"])


def test_skema_besar_mode_deny_membuang_tabel_terlarang():
    from app.services.chat_pipeline import _siapkan_skema_efektif

    role = {"permission_mode": "deny", "allowed_tables": [],
            "denied_tables": ["tabel_7"], "denied_columns": []}
    allowed, denied, _ = komposisikan_izin([], [], role, BESAR["tables"])
    schema, _ = _siapkan_skema_efektif(
        BESAR, [], allowed, denied, allow_large_schema=True)
    assert "tabel_7" not in schema["tables"]
    assert len(schema["tables"]) == 199

# Kontrak guard: jalankan cepat dengan `pytest -m contract` sebelum mengubah
# validator/penjaga, tanpa menunggu seluruh suite.
pytestmark = pytest.mark.contract
