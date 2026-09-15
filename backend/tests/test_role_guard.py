"""Test role_guard Fase C (komposisi izin tanpa DB nyata)."""
import pytest
from unittest.mock import AsyncMock

from app.services.role_guard import (
    BISNIS_ROLES,
    CHAT_ROLES,
    RoleDitolak,
    ambil_izin_role,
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
    assert bisnis_role_user({"role": "superhero"}) is None
    assert bisnis_role_user({}) is None
    assert bisnis_role_user(None) is None


@pytest.mark.anyio
async def test_ambil_izin_role():
    class PoolAda:
        async def fetchrow(self, q, *a):
            return {"allowed_tables": ["untt_penjualan"],
                    "denied_columns": ["untt_penjualan.hjpokok"],
                    "allowed_branches_mode": "own"}

    class PoolKosong:
        async def fetchrow(self, q, *a):
            return None

    class PoolRusak:
        async def fetchrow(self, q, *a):
            raise RuntimeError("db mati")

    izin = await ambil_izin_role(PoolAda(), "sales_manager")
    assert izin["allowed_tables"] == ["untt_penjualan"]
    assert izin["allowed_branches_mode"] == "own"
    # legacy / tak dikenal / baris hilang / db rusak -> None (paritas)
    assert await ambil_izin_role(PoolAda(), "user") is None
    assert await ambil_izin_role(PoolAda(), "admin") is None
    assert await ambil_izin_role(PoolKosong(), "sales_manager") is None
    assert await ambil_izin_role(PoolRusak(), "sales_manager") is None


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
    role = {"allowed_tables": ["tabel_halusinasi"],
            "denied_columns": [], "allowed_branches_mode": "own"}
    with pytest.raises(RoleDitolak):
        komposisikan_izin([], [], role, SKEMA)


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
