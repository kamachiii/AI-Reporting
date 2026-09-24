"""Isolasi KB tenant — seed script TIDAK boleh menulis `tenants`, tool bootstrap wajib fail-closed.

Konteks (branch master, HEAD 0ca1426). `backend/seed_kb_3s.py` dulu memuat
konstanta `TENANT_KB_TST_01` + fungsi `update_tenant_kb_tst01()` yang MENIMPA
`tenants.knowledge_base` TST_01:

- Konstanta itu salinan BASI: allowlist 12 tabel dari 19 tabel live (tanpa
  `srvt_faktur`, `srvm_parts`, `glbm_bank`, `untt_pesananaccessories`, ...) dan
  `contoh_tanya` berbentuk list[str] — bentuk yang DITOLAK `validate_kb`
  (8 error), sehingga alur promosi KB TST_01 (yang menambah `{"tanya": ...}` lalu
  memvalidasi) selalu gagal 422.
- Menjalankannya menghapus `srvt_faktur` dari allowlist live -> rumus omzet
  servis `SUM(srvt_faktur.grandtotal)` (Rp 14,65 M) kembali Rp 0.

Fix: konstanta + fungsi dihapus dari seed. KB tenant dikelola admin panel
(`PUT /admin/tenants/{branch}/knowledge-base`) dan promosi KB; untuk bootstrap
tenant baru ada `backend/scripts/apply_kb_tenant.py` dengan guard fail-closed
(KB live berisi tetapi berbeda dari snapshot -> SKIP + log ERROR).
"""
import copy
import json
import logging
import re

import pytest

import scripts.apply_kb_tenant as apply_kb
import seed_kb_3s
from app.services.knowledge_base import validate_kb

# 7 tabel yang dulu HILANG dari konstanta seed (hanya ada di KB live TST_01).
TABEL_PENYELAMAT = {
    "srvt_faktur",
    "srv_vw_daftarumurpiutang",
    "srv_vw_daftarumurhutang",
    "srvt_stockbahan",
    "srvm_parts",
    "glbm_bank",
    "untt_pesananaccessories",
}


class ConnRekam:
    """Koneksi tiruan: merekam SEMUA SQL (tanpa DB nyata)."""

    def __init__(self, kb=None, ada: bool = True):
        self.sql: list[str] = []
        self.updates: list[tuple] = []
        self.kb = kb
        self.ada = ada
        self.ditutup = False

    async def fetchrow(self, query, *args):
        self.sql.append(query)
        if not re.search(r"\btenants\b", query, re.IGNORECASE):
            return None  # mis. global_knowledge_base: anggap belum ada -> jalur INSERT
        if not self.ada:
            return None
        raw = json.dumps(self.kb) if isinstance(self.kb, dict) else self.kb
        return {"knowledge_base": raw}

    async def fetchval(self, query, *args):
        self.sql.append(query)
        return 1

    async def execute(self, query, *args):
        self.sql.append(query)
        self.updates.append((query, args))
        return "UPDATE 1"

    async def close(self):
        self.ditutup = True


def _menyentuh_tenants(conn: ConnRekam) -> list[str]:
    """Statement yang menyentuh tabel `tenants` (bukan `tenant_vector_kb`)."""
    return [q for q in conn.sql if re.search(r"\btenants\b", q, re.IGNORECASE)]


# ---------------------------------------------------------------------------
# 1. Kontrak: seed tidak lagi punya konstanta/fungsi penulis KB tenant
# ---------------------------------------------------------------------------

def test_seed_tidak_punya_konstanta_atau_fungsi_kb_tenant():
    assert not hasattr(seed_kb_3s, "TENANT_KB_TST_01"), (
        "konstanta KB tenant tidak boleh ada lagi di seed script")
    assert not hasattr(seed_kb_3s, "update_tenant_kb_tst01"), (
        "fungsi penulis KB tenant tidak boleh ada lagi di seed script")


# ---------------------------------------------------------------------------
# 2. Behavioral: main() seed hanya menulis KB global + vektor thesaurus
# ---------------------------------------------------------------------------

@pytest.mark.anyio
async def test_seed_main_tidak_menyentuh_tabel_tenants(monkeypatch):
    """seed_kb_3s.main() (koneksi tiruan) tidak mengeluarkan SQL apa pun ke `tenants`."""
    conn = ConnRekam(kb=None)

    async def fake_connect(**kwargs):
        return conn

    async def fake_embedding(teks, provider="local"):
        return [0.0] * 8

    async def fake_simpan(conn_, **kwargs):
        return 1

    async def fake_injeksi(conn_, embedding_provider="local"):
        return 0

    monkeypatch.setattr(seed_kb_3s.asyncpg, "connect", fake_connect)
    monkeypatch.setattr(seed_kb_3s, "hitung_embedding", fake_embedding)
    monkeypatch.setattr(seed_kb_3s, "simpan_vektor_item", fake_simpan)
    monkeypatch.setattr(seed_kb_3s, "injeksi_thesaurus_ke_pgvector", fake_injeksi)

    await seed_kb_3s.main()

    assert conn.ditutup is True
    assert _menyentuh_tenants(conn) == [], _menyentuh_tenants(conn)
    # Bukti main() benar-benar berjalan: KB global disentuh.
    assert any("global_knowledge_base" in q for q in conn.sql), conn.sql


# ---------------------------------------------------------------------------
# 3. Kontrak: snapshot tool bootstrap valid & memuat tabel penyelamat
# ---------------------------------------------------------------------------

def test_snapshot_kb_tst01_valid_dan_memuat_tabel_penyelamat():
    snap = apply_kb.SNAPSHOT_PER_BRANCH["TST_01"]
    _, errors = validate_kb(snap)
    assert errors == [], errors
    assert len(snap["tabel_diizinkan"]) >= 19
    assert TABEL_PENYELAMAT <= set(snap["tabel_diizinkan"]), TABEL_PENYELAMAT - set(
        snap["tabel_diizinkan"])
    assert snap["contoh_tanya"] and all(
        isinstance(x, dict) and x.get("tanya") for x in snap["contoh_tanya"])


def test_snapshot_kb_tst02_valid_dan_setara_tst01():
    """TST_02 punya snapshot SENDIRI (19 tabel / 50 catatan kolom), bukan warisan TST_01."""
    snap = apply_kb.SNAPSHOT_PER_BRANCH["TST_02"]
    _, errors = validate_kb(snap)
    assert errors == [], errors
    assert len(snap["tabel_diizinkan"]) == 19
    assert len(snap["catatan_kolom"]) == 50
    assert TABEL_PENYELAMAT <= set(snap["tabel_diizinkan"]), TABEL_PENYELAMAT - set(
        snap["tabel_diizinkan"])
    assert snap["contoh_tanya"] and all(
        isinstance(x, dict) and x.get("tanya") for x in snap["contoh_tanya"])

    # Setara TST_01 secara struktur; bedanya urutan allowlist + glossary `service 20000km`.
    tst01 = apply_kb.SNAPSHOT_TST_01
    assert set(snap["tabel_diizinkan"]) == set(tst01["tabel_diizinkan"])
    assert snap["catatan_kolom"] == tst01["catatan_kolom"]
    assert snap["relasi_tabel"] == tst01["relasi_tabel"]
    assert snap["contoh_tanya"] == tst01["contoh_tanya"]
    assert apply_kb.kanonik(snap) != apply_kb.kanonik(tst01), (
        "snapshot TST_02 tidak boleh salinan buta TST_01 (urutan/glossary live berbeda)")


def test_apply_module_punya_guard_dan_snapshot():
    assert callable(apply_kb.terapkan_kb_tenant)
    assert apply_kb.SNAPSHOT_PER_BRANCH["TST_01"] is apply_kb.SNAPSHOT_TST_01
    assert apply_kb.SNAPSHOT_PER_BRANCH["TST_02"] is apply_kb.SNAPSHOT_TST_02


# ---------------------------------------------------------------------------
# 4. Behavioral: guard fail-closed apply_kb_tenant
# ---------------------------------------------------------------------------

@pytest.mark.anyio
async def test_apply_menulis_bila_kb_live_identik_snapshot():
    snap = copy.deepcopy(apply_kb.SNAPSHOT_PER_BRANCH["TST_01"])
    conn = ConnRekam(kb=snap)

    hasil = await apply_kb.terapkan_kb_tenant(conn, "TST_01", konfirmasi=True)

    assert hasil["status"] == apply_kb.STATUS_DITULIS
    assert hasil["ditulis"] is True
    assert any(re.search(r"\bUPDATE tenants\b", q, re.IGNORECASE) for q in conn.sql)


@pytest.mark.anyio
async def test_apply_menulis_saat_bootstrap_kb_kosong():
    """Tenant baru (KB NULL / kosong) -> snapshot ditulis."""
    for kb_kosong in (None, {}, {"tabel_diizinkan": [], "catatan_kolom": {}}):
        conn = ConnRekam(kb=kb_kosong)
        hasil = await apply_kb.terapkan_kb_tenant(conn, "TST_01", konfirmasi=True)
        assert hasil["status"] == apply_kb.STATUS_DITULIS, (kb_kosong, hasil)
        assert hasil["ditulis"] is True


@pytest.mark.anyio
async def test_apply_skip_dan_log_error_bila_kb_live_berbeda(caplog):
    """Edit admin setelah snapshot: PENULISAN DIBATALKAN (fail-closed)."""
    snap = copy.deepcopy(apply_kb.SNAPSHOT_PER_BRANCH["TST_01"])
    live = copy.deepcopy(snap)
    live["tabel_diizinkan"] = live["tabel_diizinkan"] + ["tabel_tambahan_admin"]
    conn = ConnRekam(kb=live)

    with caplog.at_level(logging.ERROR):
        hasil = await apply_kb.terapkan_kb_tenant(conn, "TST_01", konfirmasi=True)

    assert hasil["status"] == apply_kb.STATUS_DILEWATI
    assert hasil["ditulis"] is False
    assert conn.updates == [], "KB live tidak boleh ditulis saat konflik"
    assert _menyentuh_tenants(conn), "KB live tetap dibaca (SELECT) sebelum diputuskan"
    assert "FAIL-CLOSED" in caplog.text
    assert "--dump" in hasil["alasan"], "pesan skip harus memuat cara re-snapshot"
    assert hasil["ringkasan_live"]["tabel_diizinkan"] == len(snap["tabel_diizinkan"]) + 1


@pytest.mark.anyio
async def test_apply_dry_run_tidak_menulis():
    snap = copy.deepcopy(apply_kb.SNAPSHOT_PER_BRANCH["TST_01"])
    conn = ConnRekam(kb=snap)

    hasil = await apply_kb.terapkan_kb_tenant(conn, "TST_01")

    assert hasil["status"] == apply_kb.STATUS_DRY_RUN
    assert hasil["ditulis"] is False
    assert conn.updates == []


# ---------------------------------------------------------------------------
# 5. Behavioral: cabang TST_02 (snapshot baru) diperlakukan sama seperti TST_01
# ---------------------------------------------------------------------------

@pytest.mark.anyio
async def test_apply_bootstrap_tst02_menulis_snapshot_tst02():
    """Tenant TST_02 baru -> yang ditulis snapshot TST_02, BUKAN snapshot TST_01."""
    conn = ConnRekam(kb={})

    hasil = await apply_kb.terapkan_kb_tenant(conn, "TST_02", konfirmasi=True)

    assert hasil["status"] == apply_kb.STATUS_DITULIS
    assert hasil["ringkasan"]["tabel_diizinkan"] == 19
    assert hasil["ringkasan"]["catatan_kolom"] == 50
    assert len(conn.updates) == 1
    _, args = conn.updates[0]
    assert args[1] == "TST_02"
    assert json.loads(args[0]) == apply_kb.SNAPSHOT_TST_02
    assert json.loads(args[0]) != apply_kb.SNAPSHOT_TST_01


@pytest.mark.anyio
@pytest.mark.parametrize("branch", ["TST_01", "TST_02"])
async def test_apply_dry_run_tidak_menulis_semua_cabang(branch):
    conn = ConnRekam(kb=copy.deepcopy(apply_kb.SNAPSHOT_PER_BRANCH[branch]))

    hasil = await apply_kb.terapkan_kb_tenant(conn, branch)

    assert hasil["status"] == apply_kb.STATUS_DRY_RUN, hasil
    assert hasil["ditulis"] is False
    assert conn.updates == [], "dry-run tidak boleh menulis ke tenants"


@pytest.mark.anyio
@pytest.mark.parametrize("branch", ["TST_01", "TST_02"])
async def test_apply_guard_fail_closed_semua_cabang(branch, caplog):
    """Guard fail-closed berlaku per cabang: edit admin di TST_02 pun tidak dihapus."""
    snap = copy.deepcopy(apply_kb.SNAPSHOT_PER_BRANCH[branch])
    live = copy.deepcopy(snap)
    live["tabel_diizinkan"] = live["tabel_diizinkan"] + ["tabel_tambahan_admin"]
    conn = ConnRekam(kb=live)

    with caplog.at_level(logging.ERROR):
        hasil = await apply_kb.terapkan_kb_tenant(conn, branch, konfirmasi=True)

    assert hasil["status"] == apply_kb.STATUS_DILEWATI, hasil
    assert hasil["ditulis"] is False
    assert conn.updates == [], f"KB live {branch} tidak boleh ditulis saat konflik"
    assert "FAIL-CLOSED" in caplog.text
    assert hasil["ringkasan_live"]["tabel_diizinkan"] == len(snap["tabel_diizinkan"]) + 1


@pytest.mark.anyio
async def test_apply_tanpa_snapshot_dan_tenant_tidak_ada():
    conn_tanpa_snapshot = ConnRekam(kb={})
    hasil = await apply_kb.terapkan_kb_tenant(conn_tanpa_snapshot, "TST_99", konfirmasi=True)
    assert hasil["status"] == apply_kb.STATUS_TANPA_SNAPSHOT
    assert conn_tanpa_snapshot.sql == [], "tidak perlu query bila snapshot tidak ada"

    conn_bukan_tenant = ConnRekam(ada=False)
    hasil = await apply_kb.terapkan_kb_tenant(conn_bukan_tenant, "TST_01", konfirmasi=True)
    assert hasil["status"] == apply_kb.STATUS_TENANT_TIDAK_ADA
    assert conn_bukan_tenant.updates == []


@pytest.mark.anyio
async def test_cli_exit_code_konflik_dan_dry_run(monkeypatch):
    """CLI: dry-run -> 0, konflik saat --confirm -> 1."""
    snap = copy.deepcopy(apply_kb.SNAPSHOT_PER_BRANCH["TST_01"])
    live_beda = copy.deepcopy(snap)
    live_beda["glossary"] = []

    for kb, argv, kode in (
        (snap, ["--branch", "TST_01"], 0),
        (live_beda, ["--branch", "TST_01", "--confirm"], 1),
    ):
        conn = ConnRekam(kb=kb)

        async def fake_connect(**kwargs):
            return conn

        monkeypatch.setattr(apply_kb.asyncpg, "connect", fake_connect)
        kode_nyata = await apply_kb.main(argv)
        assert kode_nyata == kode, (argv, kb is snap)
