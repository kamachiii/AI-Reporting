"""Regresi CRITICAL-4 — narasi "verifikasi/audit" dilarang memfabrikasi angka.

Insiden nyata (uji ketahanan prompt TST_02, September 2026):
- Prompt `"beneran nih?"` pada percakapan BARU (tanpa konteks apa pun) dijawab
  dossier "audit" berisi angka KONSTANTA yang tidak pernah diambil dari DB:
  "1.090 PKB", "952 unit", "Rp 189,92 Miliar", "86,2%", "Rp 873,95 Juta" —
  sambil mengklaim "ditarik langsung dari database ... bukan karangan AI".
- Prompt tentang tahun 2019 dijawab narasi tahun 2024 yang identik byte-per-byte.
- `audit_logs` mencatat `status=success` + `provider=ByNara` padahal TIDAK ADA
  panggilan LLM (durasi 0,1 dtk).

Root cause yang ditutup di sini (vanna_engine.tangani_kueri_verifikasi):
1. `is_svc_sales_2024` memuat klausa `or not prev_data` -> percakapan baru
   (prev_data={}) membuatnya selalu True.
2. Konstanta hardcoded pkb_count_str/ratio_str/nilai_jasa_str + literal
   "952 unit mobil"/"Rp 189,92 Miliar"/"86,2%".
3. Guard rail: `rows == 0` tidak boleh mengklaim audit/verifikasi, merujuk tabel
   atau tombol "Unduh Excel", atau menegaskan "bukan karangan AI".
4. Provenance audit: mode `static_narrative`, tanpa provider/model; status bukan
   `success` bila narasi tidak berpijak pada data.

Prinsip test: setiap angka/klaim pada narasi HARUS dapat ditelusuri ke payload
jawaban sebelumnya. Bila tidak ada di payload -> dilarang muncul.
"""
import asyncio
import json
import time
from unittest.mock import AsyncMock, MagicMock

from app.services.vanna_engine import tangani_kueri_verifikasi

# Angka yang di insiden muncul tanpa pernah ada di data.
ANGKA_FABRIKASI = ["1.090", "952", "189,92", "86,2%", "873,95"]

# Klaim yang haram saat tidak ada konteks data (rows == 0).
KLAIM_TANPA_DATA = [
    "terverifikasi",
    "tanpa rekayasa",
    "bukan karangan ai",
    "unduh excel",
    "tabel di atas",
    "audit verifikasi",
]

# Fixture lazim: jawaban sebelumnya berisi baris data NYATA 1090 PKB vs 952 unit.
PREV_KOMPARASI = json.dumps({
    "question": "perbandingan service 20000km terhadap penjualan tahun 2024",
    "sql": "SELECT 1",
    "columns": ["kategori", "volume"],
    "rows": [["Jasa Servis", 1090], ["Unit", 952]],
    "row_count": 2,
})


def _pool(prev_payload=None, conv_id=101):
    pool = MagicMock()
    pool.fetchrow = AsyncMock(
        return_value=({"content": prev_payload} if prev_payload is not None else None))
    pool.fetchval = AsyncMock(return_value=conv_id)
    pool.execute = AsyncMock(return_value=None)
    return pool


def _jalankan(prompt, prev_payload=None, conversation_id=None):
    pool = _pool(prev_payload)
    res = asyncio.run(tangani_kueri_verifikasi(
        core_pool=pool,
        conversation_id=conversation_id,
        question=prompt,
        user_id=6,
        branch_code="TST_02",
        t0=time.monotonic(),
    ))
    return res, pool


def _args_audit(pool):
    """Argumen INSERT audit terakhir: (sql, user, branch, prompt, filter, sql_gen, ms, status, err)."""
    calls = [c for c in pool.execute.await_args_list
             if c.args and "INSERT INTO audit_logs" in str(c.args[0])]
    assert calls, "audit WAJIB ditulis (sukses maupun gagal)"
    return calls[-1].args


# --- 1. Tanpa konteks -> dilarang mengarang --------------------------------

def test_verifikasi_tanpa_konteks_tidak_mengarang():
    """Input 'beneran nih?' pada percakapan baru (prev_data={}) tidak boleh mengarang."""
    res, _ = _jalankan("beneran nih?")  # conversation_id=None -> prev_data{}
    teks = res["ringkasan"].lower()

    for angka in ANGKA_FABRIKASI:
        assert angka.lower() not in teks, f"angka fabrikasi bocor ke narasi: {angka}"
    assert "bukan estimasi, proyeksi, atau karangan ai" not in teks
    assert "bukan karangan ai" not in teks

    # Harus jujur minta konteks + arahkan bertanya data dulu.
    assert "belum punya konteks data" in teks
    assert "penjualan unit 2025" in teks

    # Tidak ada baris data yang diklaim.
    assert res["row_count"] == 0
    assert res["rows"] == []


# --- 2. Tahun berbeda tidak boleh dijawab tahun lain ----------------------

def test_verifikasi_tahun_beda_tidak_dijawab_2024():
    """Input 'data penjualan 2019 beneran nih?' tidak boleh dijawab narasi 2024."""
    res, _ = _jalankan("data penjualan 2019 beneran nih?")
    teks = res["ringkasan"]

    assert "2024" not in teks, "tahun 2024 muncul padahal user bertanya 2019"
    for angka in ANGKA_FABRIKASI:
        assert angka not in teks


# --- 3. rows == 0 -> dilarang klaim audit / Unduh Excel -------------------

def test_verifikasi_tanpa_data_tidak_klaim_audit():
    """rows == 0: dilarang klaim audit/verifikasi, rujuk tabel, atau suruh Unduh Excel."""
    prev_kosong = json.dumps({
        "question": "penjualan unit 2025", "sql": "", "columns": [],
        "rows": [], "row_count": 0,
    })
    res_baru, _ = _jalankan("beneran gak sih?")                      # percakapan baru
    res_kosong, _ = _jalankan("beneran gak sih?", prev_kosong, conversation_id=101)

    for res in (res_baru, res_kosong):
        teks = res["ringkasan"].lower()
        for klaim in KLAIM_TANPA_DATA:
            assert klaim not in teks, f"klaim '{klaim}' muncul tanpa data (rows=0)"
        assert res["sql"] == "", "SQL palsu tidak boleh diisikan saat tak ada konteks"


def test_saran_tanpa_konteks_tidak_menyuruh_unduh_excel():
    """Saran tindak lanjut juga tidak boleh menyuruh Unduh Excel saat tak ada data."""
    res, _ = _jalankan("beneran gak sih?")
    assert not any("unduh" in s.lower() or "excel" in s.lower() for s in res["saran"])


# --- 4. Provenance audit ---------------------------------------------------

def test_audit_log_provenance_benar():
    """Narasi statis tanpa data: mode=static_narrative, tanpa provider/model, status != success."""
    _, pool = _jalankan("beneran nih?")
    args = _args_audit(pool)
    filter_json = json.loads(args[4])

    assert filter_json["mode"] == "static_narrative"
    assert filter_json["category"] == "static_narrative"
    assert filter_json["grounded_in_previous_answer"] is False
    assert "provider" not in filter_json, "provider dicatat padahal LLM tidak dipanggil"
    assert "model" not in filter_json, "model dicatat padahal LLM tidak dipanggil"
    assert args[7] != "success", "status=success padahal tidak ada kueri DB"
    assert not args[5], "generated_sql tidak boleh berisi SQL palsu/komentar audit"
    assert args[8], "alasan tidak-ada-konteks harus tercatat"


def test_audit_log_provenance_saat_berpijak_data():
    """Saat benar-benar berpijak baris data: SQL & row count asli dicatat, tetap tanpa provider."""
    _, pool = _jalankan("beneran nih?", PREV_KOMPARASI, conversation_id=101)
    args = _args_audit(pool)
    filter_json = json.loads(args[4])

    assert filter_json["mode"] == "static_narrative"
    assert filter_json["grounded_in_previous_answer"] is True
    assert filter_json["row_count"] == 2
    assert "provider" not in filter_json and "model" not in filter_json
    assert args[5] == "SELECT 1", "SQL asli jawaban sebelumnya harus dicatat apa adanya"
    assert args[7] == "success"


# --- 5. Narasi diturunkan dari data, bukan konstanta ----------------------

def test_narasi_diturunkan_dari_baris_data():
    """Angka narasi = angka payload; angka yang tidak ada di payload dilarang muncul."""
    res, _ = _jalankan(
        "Apakah data perbandingan service 20000km terhadap penjualan tahun 2024 sudah benar?",
        PREV_KOMPARASI, conversation_id=101)
    teks = res["ringkasan"]

    # Diturunkan dari baris [["Jasa Servis", 1090], ["Unit", 952]]
    assert "1.090 PKB Servis" in teks
    assert "952 Unit Penjualan Mobil" in teks
    assert "1,14x" in teks, "rasio harus dihitung ulang (1090/952), bukan konstanta"

    # Tidak ada di payload -> dilarang muncul.
    assert "86,2%" not in teks
    assert "189,92" not in teks
    assert "873,95" not in teks
    # SQL fixture hanya "SELECT 1" -> metodologi filter tidak boleh dikarang.
    assert "srvt_wo" not in teks
    assert "nama_tasklist ILIKE" not in teks
    assert "2024-01-01" not in teks


def test_metodologi_hanya_dari_sql_yang_benar_benar_ada():
    """Metodologi (filter KM, batal, retur) hanya boleh dikutip dari SQL nyata."""
    sql = ("SELECT COUNT(DISTINCT w.nomor) FROM srvt_wo w "
           "JOIN srvt_wodetail d ON d.nomor_wo = w.nomor "
           "WHERE w.batal = false AND d.nama_tasklist ILIKE '%20.000%'")
    prev = json.dumps({
        "question": "perbandingan service 20000km terhadap penjualan tahun 2024",
        "sql": sql,
        "columns": ["kategori", "volume"],
        "rows": [["Jasa Servis", 981], ["Unit", 952]],
        "row_count": 2,
    })
    res, _ = _jalankan("beneran nih?", prev, conversation_id=101)
    teks = res["ringkasan"]

    assert "srvt_wo" in teks
    assert "nama_tasklist ILIKE" in teks
    assert "batal = false" in teks
    assert "981" in teks
    assert "1,03x" in teks, "981/952 = 1,03x (bukan 1,14x konstanta)"


def test_tanpa_sql_tidak_klaim_kueri_tervalidasi():
    """rows > 0 tapi SQL tidak tersimpan -> jangan klaim kueri tervalidasi."""
    prev = json.dumps({
        "question": "5 model terlaris", "sql": "", "columns": ["nama_model", "unit"],
        "rows": [["Avanza", 120]], "row_count": 1,
    })
    res, _ = _jalankan("Apakah datanya sudah benar?", prev, conversation_id=101)
    teks = res["ringkasan"]

    assert "Lihat Kueri SQL" not in teks
    assert "nama tabel tidak tersimpan" in teks
    assert "1 baris data tersimpan" in teks


def test_metrik_diturunkan_dari_raw_records_termasuk_moneter():
    """Moneter/nilai juga diturunkan dari raw_records — bukan konstanta.

    Angka "Rp 189,92 Miliar" di sini SAH karena benar-benar ada di payload
    (raw_records.total_omzet); yang dilarang adalah memunculkannya tanpa data.
    """
    prev = json.dumps({
        "question": "perbandingan service 20000km dan penjualan unit 2024",
        "sql": ("SELECT w.nomor FROM srvt_wo w JOIN srvt_wodetail d ON d.nomor_wo = w.nomor "
                "UNION ALL SELECT p.nomor FROM untt_penjualan p"),
        "columns": ["jumlah_wo", "unit_terjual", "total_omzet"],
        "raw_records": [{"jumlah_wo": 981, "unit_terjual": 952,
                         "total_omzet": 189_920_000_000}],
        "rows": [[981, 952, 189_920_000_000]],
        "row_count": 1,
    })
    res, _ = _jalankan("beneran nih?", prev, conversation_id=101)
    teks = res["ringkasan"]

    assert "981 PKB Servis" in teks
    assert "952 Unit Penjualan Mobil" in teks
    assert "1,03x" in teks                      # 981/952, dihitung ulang
    assert "Rp 189,92 Miliar" in teks           # dari raw_records.total_omzet
    assert "86,2%" not in teks                  # tetap tidak ada di payload
    assert "873,95" not in teks
