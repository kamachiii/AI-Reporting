"""Regresi LOW-5: referensi waktu user-facing tidak boleh memakai tahun literal.

Konteks insiden: uji UI September 2026 menemukan saran pertanyaan menampilkan
"Berapa total pendapatan servis bengkel tahun 2025?" padahal seharusnya tahun
berjalan (2026).

Single source of truth: tahun_referensi() (kategori a & b2) dan
tahun_keyword_set() = {N-1, N, N+1} (kategori b3). Data historis/snapshot
cut-off (kategori b1) tetap literal.

Prinsip test: output saran/label & Smart Context Note HARUS memuat tahun
berjalan, keyword matching menerima N/N+1, dan tidak ada literal "2025" yang
bocor ke saran (kecuali 2025 memang tahun berjalan).
"""
import asyncio
import json
import time
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock

from app.services.vanna_engine import (
    BUSINESS_DATA_KEYWORDS,
    _cocokkan_kata_kunci_bisnis,
    _format_ringkasan_otomatis,
    tahun_keyword_set,
    tahun_referensi,
    tangani_kueri_eksplanatori,
    tangani_kueri_panduan_umum,
    tangani_kueri_percakapan,
    tangani_kueri_verifikasi,
)

TAHUN = datetime.now().year


def _pastikan_tidak_bocor_2025(teks_list):
    """Literal 2025 sah bila 2025 = tahun berjalan (N) atau tahun penuh terakhir (N-1)."""
    if 2025 in {TAHUN, TAHUN - 1}:
        return
    bocor = [t for t in teks_list if "2025" in t]
    assert not bocor, f"literal 2025 bocor ke saran user: {bocor}"


class _StubCorePool:
    """Stub minimal core_pool untuk jalur percakapan tanpa DB nyata."""

    def __init__(self, assistant_content=None):
        self.content = assistant_content

    async def fetchrow(self, query, *args):
        if "FROM messages" in query:
            if self.content is not None:
                return {"content": self.content}
            return None
        if "FROM conversations" in query:
            return {"id": 99}
        return None

    async def fetchval(self, query, *args):
        return 99

    async def execute(self, query, *args):
        return "INSERT 0 1"


def test_tahun_referensi_helper():
    assert tahun_referensi() == datetime.now().year


def test_tahun_keyword_set_mencakup_n_minus_1_n_n_plus_1():
    assert tahun_keyword_set() == {str(TAHUN - 1), str(TAHUN), str(TAHUN + 1)}
    for th in (TAHUN - 1, TAHUN, TAHUN + 1):
        assert str(th) in BUSINESS_DATA_KEYWORDS


def test_keyword_matching_menerima_tahun_berjalan_dan_berikutnya():
    """b3: kueri tahun N+1 harus tetap terdeteksi tanpa update manual."""
    assert _cocokkan_kata_kunci_bisnis(str(TAHUN)) is True
    assert _cocokkan_kata_kunci_bisnis(str(TAHUN + 1)) is True
    assert _cocokkan_kata_kunci_bisnis(str(TAHUN - 1)) is True
    assert _cocokkan_kata_kunci_bisnis(str(TAHUN + 2)) is False


def test_smart_context_note_netral_tanpa_klaim_cutoff():
    """b2 Opsi 3: note netral — tidak boleh mengklaim bulan/cut-off spesifik."""
    teks = _format_ringkasan_otomatis(
        [["Avanza", 10]], ["nama_model", "total_unit"], question="tahun ini"
    )
    # Bug lama: klaim cut-off palsu "Juni {tahun berjalan}".
    assert f"Juni {TAHUN}" not in teks, teks
    for bulan in (
        "Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli",
        "Agustus", "September", "Oktober", "November", "Desember",
    ):
        assert bulan not in teks, (bulan, teks)
    assert "cut-off aktual dilaporkan saat" in teks, teks
    assert "tahun penuh terakhir" in teks, teks
    assert f"{TAHUN - 1} atau {TAHUN - 2}" in teks, teks

    teks_lain = _format_ringkasan_otomatis(
        [["Avanza", 10]], ["nama_model", "total_unit"], question="penjualan"
    )
    assert "Catatan Analitik" not in teks_lain


def test_saran_2024_user_facing_dinamis():
    """2024 user-facing -> tahun_referensi()-1; narasi kanonik historis tak disentuh."""
    res_guide = asyncio.run(
        tangani_kueri_panduan_umum(_StubCorePool(), 99, "kasih aku dong data data", 1, "TST_01", 0.0)
    )
    assert any(str(TAHUN - 1) in s for s in res_guide["saran"]), res_guide["saran"]
    if TAHUN - 1 != 2024:
        assert not any("2024" in s for s in res_guide["saran"]), res_guide["saran"]

    res_explan = asyncio.run(
        tangani_kueri_eksplanatori(_StubCorePool(), 99, "ini data apa?", 1, "TST_01", 0.0)
    )
    assert any(str(TAHUN - 1) in s for s in res_explan["saran"]), res_explan["saran"]
    if TAHUN - 1 != 2024:
        assert not any("2024" in s for s in res_explan["saran"]), res_explan["saran"]


def test_saran_panduan_umum_memakai_tahun_berjalan():
    res = asyncio.run(
        tangani_kueri_panduan_umum(_StubCorePool(), 99, "kasih aku dong data data", 1, "TST_01", 0.0)
    )
    assert any(str(TAHUN) in s for s in res["saran"]), res["saran"]
    _pastikan_tidak_bocor_2025(res["saran"])


def test_saran_percakapan_dan_pending_proposal_memakai_tahun_berjalan():
    res = asyncio.run(
        tangani_kueri_percakapan(_StubCorePool(), 1, "apa itu PKB?", 1, "TST_01", 0.0)
    )
    assert any(str(TAHUN) in s for s in res["saran"]), res["saran"]
    _pastikan_tidak_bocor_2025(res["saran"])

    proposal = res.get("pending_proposal") or {}
    kandidat = [
        f"{o.get('label', '')} {o.get('query', '')}"
        for o in proposal.get("options", [])
    ]
    kandidat.append(str((proposal.get("default_action") or {}).get("query", "")))
    assert any(str(TAHUN) in t for t in kandidat), kandidat
    _pastikan_tidak_bocor_2025(kandidat)


def test_saran_eksplanatori_memakai_tahun_berjalan():
    res = asyncio.run(
        tangani_kueri_eksplanatori(_StubCorePool(), 99, "ini data apa?", 1, "TST_01", 0.0)
    )
    assert any(str(TAHUN) in s for s in res["saran"]), res["saran"]
    _pastikan_tidak_bocor_2025(res["saran"])


def test_saran_verifikasi_tahun_penuh_memakai_tahun_penuh_terakhir():
    """Saran 'tahun penuh X' tidak boleh terpaku 2025; pakai tahun penuh terakhir."""
    mock_pool = MagicMock()
    payload = json.dumps({
        "question": "perbandingan service 20000km terhadap penjualan tahun 2024",
        "sql": "SELECT 1",
        "tabs": [{"id": "servis", "title": "Jasa Servis Bengkel", "rows": [[2024, 1090]]}],
        "rows": [[2024, 1090]],
        "columns": ["tahun", "volume"],
        "row_count": 1,
    })
    mock_pool.fetchrow = AsyncMock(return_value={"content": payload})
    mock_pool.fetchval = AsyncMock(return_value=101)
    mock_pool.execute = AsyncMock(return_value=None)

    res = asyncio.run(tangani_kueri_verifikasi(
        core_pool=mock_pool,
        conversation_id=101,
        question="Apakah data perbandingan service 20000km terhadap penjualan tahun 2024 sudah benar?",
        user_id=1,
        branch_code="TST_01",
        t0=time.monotonic(),
    ))
    # "tahun penuh" sengaja tanpa angka agar tidak pernah terpaku tahun tertentu
    saran_tahun_penuh = [s for s in res["saran"] if "tahun penuh" in s]
    assert saran_tahun_penuh, res["saran"]
    assert any(s.endswith("tahun penuh terakhir") for s in saran_tahun_penuh), saran_tahun_penuh
    _pastikan_tidak_bocor_2025(res["saran"])
