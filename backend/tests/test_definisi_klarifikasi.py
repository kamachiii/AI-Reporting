"""Definisi admin harus sampai ke tahap yang memutuskan "jawab atau tanya".

Latar: glossary KB hanya dipakai saat menyusun SQL. Tahap yang memilih antara
run_sql dan respond_to_conversation tidak menerimanya, sehingga AI bertanya
tentang istilah yang sudah didefinisikan admin. Tes ini mengunci penyambungan
itu, plus batasnya: kandidat pemetaan yang belum disahkan tetap boleh ditanyakan.
"""
from app.services.conversation_intent import build_conversation_tool, instruksi_definisi
from app.services.vanna_context import definisi_untuk_klarifikasi, runtime_kb_items

KW = {"batal": False, "retur": False}


def skema():
    return {"tables": {
        "untt_pembelian": {"columns": [
            {"name": "nomor", "data_type": "text", "nullable": False},
            {"name": "tglinvoice", "data_type": "date", "nullable": True},
            {"name": "batal", "data_type": "boolean", "nullable": True},
            {"name": "retur", "data_type": "boolean", "nullable": True},
            {"name": "hpunit", "data_type": "numeric", "nullable": True},
            {"name": "hpdpp", "data_type": "numeric", "nullable": True},
            {"name": "hpppn", "data_type": "numeric", "nullable": True},
        ], "primary_key": ["nomor"]},
    }}


def kb_dengan(glossary):
    return {"glossary": glossary, "catatan_kolom": {}, "relasi_tabel": []}


PEMBELIAN = {"istilah": "harga total pembelian",
             "arti": "Nilai tersimpan untt_pembelian.hpunit, termasuk PPN."}


def test_definisi_admin_masuk_ke_prompt_pengambil_keputusan():
    items = runtime_kb_items(skema(), kb_dengan([PEMBELIAN]))
    teks = definisi_untuk_klarifikasi(items, "berapa total pembelian tahun 2024?")
    assert "harga total pembelian" in teks
    assert "untt_pembelian.hpunit" in teks
    # Aturan lanjutannya harus menyebut larangan bertanya ulang.
    aturan = instruksi_definisi(teks)
    assert "BUKAN ambiguitas" in aturan
    assert "Jangan" in aturan and "clarification" in aturan


def test_deskripsi_tool_memuat_definisi_dan_aturan_prioritas():
    tanpa = build_conversation_tool([], [], [], question="halo")
    assert "DEFINISI MENGIKAT" not in tanpa.description

    dengan = build_conversation_tool(
        [], [], [], question="berapa total pembelian 2024?",
        definisi="- harga total pembelian: Nilai untt_pembelian.hpunit, termasuk PPN.")
    assert "DEFINISI MENGIKAT DARI ADMIN" in dengan.description
    assert "untt_pembelian.hpunit" in dengan.description
    # Instruksi routing lama harus tetap utuh, bukan tertimpa.
    assert "respond_to_conversation" in dengan.description


def test_istilah_lain_tidak_ikut_membanjiri_prompt():
    items = runtime_kb_items(skema(), kb_dengan([
        PEMBELIAN,
        {"istilah": "kunjungan servis", "arti": "COUNT(DISTINCT srvt_wo.nomor)."},
    ]))
    teks = definisi_untuk_klarifikasi(items, "berapa total pembelian 2024?")
    assert "harga total pembelian" in teks
    assert "kunjungan servis" not in teks


def test_kandidat_pemetaan_yang_belum_disahkan_tetap_boleh_ditanyakan():
    """Definisi yang belum disahkan pemilik data tidak boleh mematikan klarifikasi."""
    items = [
        {"id": "definition:vehicle_model", "jenis": "glosarium",
         "judul": "Model dan tipe kendaraan berbeda",
         "tabel": ["untt_pembelian"], "sumber": "application_schema_mapping",
         "kb_review": {"category": "candidate_physical_mapping",
                       "business_authority_approved": False},
         "isi": "Model kendaraan memakai nama master untm_model.nama."},
        {"id": "glossary:0", "jenis": "glosarium", "judul": "harga total pembelian",
         "tabel": ["untt_pembelian"], "sumber": "merged_tenant_global_kb",
         "isi": "Nilai tersimpan untt_pembelian.hpunit, termasuk PPN."},
    ]
    teks = definisi_untuk_klarifikasi(items, "harga total pembelian per model 2024")
    assert "harga total pembelian" in teks
    assert "untm_model.nama" not in teks


def _item(isi, judul, nomor=0, jenis="glosarium", review=None):
    return {"id": f"glossary:{nomor}", "jenis": jenis, "judul": judul,
            "tabel": ["srvt_wodetail"], "sumber": "merged_tenant_global_kb",
            "isi": isi, **({"kb_review": review} if review else {})}


def test_peringkat_tanpa_dasar_tidak_lagi_memblokir_permintaan():
    """Keputusan 18 Nov: "terbaik" tanpa dasar dijawab dengan asumsi, bukan ditanya.

    Memblokir permintaan memaksa pengguna memilih sesuatu yang bukan wewenangnya,
    sementara admin bisa memperbaikinya permanen.
    """
    from app.services.vanna_request_state import unresolved_choice
    for tanya in ("mekanik terbaik tahun 2024?", "mekanik terbaik siapa di cabang ini?",
                  "salesman terbaik tahun 2024?"):
        assert unresolved_choice({}, tanya, schema={"tables": {}},
                                 runtime_kb=[]) is None
    # Kelas B tetap ditanya: salahnya tidak terlihat pada hasil.
    from app.services.vanna_context import request_context
    kelas_b = ('Bandingkan nilai jasa header dengan jumlah subtotal rincian jasa '
               'untuk seluruh faktur servis non-batal tahun 2024, termasuk faktur '
               'tanpa rincian.')
    assert unresolved_choice(request_context(kelas_b, kelas_b), kelas_b) is not None


def test_asumsi_peringkat_mendeteksi_dasar_yang_dipilih_sistem():
    from app.services.vanna_context import asumsi_peringkat, catatan_asumsi, subjek_terbaik

    assert subjek_terbaik("mekanik terbaik tahun 2024?") == {"mekanik"}
    info = asumsi_peringkat("mekanik terbaik tahun 2024?", {"ranking": {"basis": "money"}})
    assert info == {"istilah": "mekanik", "dasar": "money", "dasar_sumber": "diminta"}
    assert catatan_asumsi("mekanik terbaik tahun 2024?",
                          {"ranking": {"basis": "money"}}) == (
        "Dihitung dengan asumsi nilai tertinggi untuk mekanik.")

    # Pengguna sudah menyebut dasarnya -> bukan asumsi.
    assert asumsi_peringkat("mekanik terbaik berdasarkan pendapatan jasa", {}) is None
    # Bukan pertanyaan peringkat.
    assert asumsi_peringkat("berapa total penjualan 2024?", {}) is None
    # Jawaban sudah menyebut asumsi -> jangan diulang sistem.
    assert catatan_asumsi("mekanik terbaik 2024?", {"ranking": {"basis": "quantity"}},
                          "Dihitung dengan asumsi jumlah terbanyak.") == ""


def test_catatan_asumsi_tetap_ada_walau_agent_tidak_mencatat_dasar():
    """Ketergantungan pada pengakuan model akan rapuh; catatan harus tetap muncul."""
    from app.services.vanna_context import catatan_asumsi
    catatan = catatan_asumsi("mekanik terbaik tahun 2024?", None)
    assert catatan == ("Dihitung dengan asumsi nilai tertinggi untuk mekanik "
                       "karena dasar peringkat tidak disebut.")


def test_catatan_asumsi_menyebut_dasar_yang_sama_dengan_penyusun_sql():
    """Catatan, SQL, dan pemberitahuan admin memakai satu penentu dasar."""
    from app.services.result_semantics import dasar_peringkat, requested_metric_focus
    from app.services.vanna_context import catatan_asumsi

    kasus = [
        ("salesman terbaik 2024", {}, "Dihitung dengan asumsi nilai tertinggi untuk salesman "
                                       "karena dasar peringkat tidak disebut."),
        ("salesman terbaik 2024", {"ranking": {"basis": "quantity"}},
         "Dihitung dengan asumsi jumlah terbanyak untuk salesman."),
        ("mekanik terbaik 2024", {"ranking": {"basis": "money"}},
         "Dihitung dengan asumsi nilai tertinggi untuk mekanik."),
    ]
    for question, spec, harapan in kasus:
        dasar, sumber = dasar_peringkat(spec, question)
        assert dasar == (requested_metric_focus(spec, question) or "money")
        assert sumber in {"diminta", "disebut", "sistem"}
        assert catatan_asumsi(question, spec) == harapan


def test_definisi_yang_belum_ada_dicatat_untuk_admin():
    """Jawabannya berhasil, tapi celah definisinya harus sampai ke admin."""
    import asyncio

    from app.services.admin_error_incidents import record_missing_definition

    class Pool:
        def __init__(self):
            self.panggilan = []

        async def execute(self, sql, *args):
            self.panggilan.append((sql, args))

    pool = Pool()
    assert asyncio.run(record_missing_definition(
        pool, istilah="mekanik terbaik", dasar="money",
        branch_code="TST_01", role="user")) is True
    assert len(pool.panggilan) == 1
    sql, args = pool.panggilan[0]
    assert "admin_error_incidents" in sql
    assert "missing_definition" in sql
    # Argumen: fingerprint, dasar, branch, role, summary
    assert args[1] == "money" and args[2] == "TST_01" and args[3] == "user"
    # Pemberitahuan admin menyebut dasar yang dipakai, bukan hanya istilahnya.
    assert "nilai tertinggi" in args[4] and "otomatis" in args[4]

    pool_kata = Pool()
    asyncio.run(record_missing_definition(
        pool_kata, istilah="mekanik terbaik", dasar="quantity",
        dasar_sumber="disebut", branch_code="TST_01"))
    assert "diambil dari kata di pertanyaan" in pool_kata.panggilan[0][1][4]
    assert "mekanik terbaik" in args[4]
    assert "nilai tertinggi" in args[4]
    assert "money" not in args[4]  # ringkasan admin memakai bahasa manusia

    # Istilah yang sama, dasar berbeda -> fingerprint hanya bergantung istilah+cabang,
    # sehingga muncul sebagai satu baris dengan penghitung, bukan baris baru.
    pool2 = Pool()
    asyncio.run(record_missing_definition(
        pool2, istilah="Mekanik Terbaik", dasar="quantity", branch_code="TST_01"))
    assert pool2.panggilan[0][1][0] == args[0]

    # Tanpa istilah -> tidak mencatat sampah.
    pool3 = Pool()
    assert asyncio.run(record_missing_definition(
        pool3, istilah="  ", dasar="money", branch_code="TST_01")) is False
    assert pool3.panggilan == []


def test_pencatatan_definisi_gagal_tidak_menyentuh_jawaban():
    """Best-effort: kegagalan mencatat tidak boleh menjatuhkan respons."""
    import asyncio

    from app.services.admin_error_incidents import record_missing_definition

    class PoolRusak:
        async def execute(self, *a, **k):
            raise RuntimeError("database mati")

    assert asyncio.run(record_missing_definition(
        PoolRusak(), istilah="mekanik terbaik", dasar="money",
        branch_code="TST_01")) is False


def test_deskripsi_stabil_bila_routing_di_system_definisi_pindah_ke_bagian_dinamis():
    """Agent platform: instruksi routing di system prompt, deskripsi tool stabil.

    Definisi admin tetap sampai ke tahap pengambil keputusan, lewat bagian
    dinamis system prompt (dynamic_instruction), bukan lewat deskripsi tool.
    """
    from app.services.conversation_intent import CONVERSATION_ROUTING_INSTRUCTION
    a = build_conversation_tool([], [], [], question="halo", routing_in_system=True)
    b = build_conversation_tool(
        [], [], [], question="berapa total pembelian 2024?", routing_in_system=True,
        failure_context={"safe_reason": "x"},
        definisi="- harga total pembelian: Nilai untt_pembelian.hpunit, termasuk PPN.")
    assert a.description == b.description
    # Instruksi routing lengkap tidak disalin ke deskripsi (hanya dirujuk).
    assert len(a.description) < len(CONVERSATION_ROUTING_INSTRUCTION) / 4
    assert "respond_to_conversation" not in a.dynamic_instruction
    assert "DEFINISI MENGIKAT DARI ADMIN" in b.dynamic_instruction
    assert "untt_pembelian.hpunit" in b.dynamic_instruction
    assert "failure_explanation" in b.dynamic_instruction
    assert a.dynamic_instruction == ""
