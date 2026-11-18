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


def test_gate_ranking_basis_tertutup_oleh_definisi_yang_menyebut_ukuran():
    """Gate keras server tidak boleh menolak ukuran yang sudah didefinisikan admin."""
    from app.services.vanna_request_state import unresolved_choice

    def item(isi, judul="mekanik terbaik", nomor=0):
        return {"id": f"glossary:{nomor}", "jenis": "glosarium", "judul": judul,
                "tabel": ["srvt_wodetail"], "sumber": "merged_tenant_global_kb",
                "isi": isi}

    tanya = "mekanik terbaik siapa di cabang ini?"
    satu = [item("Mekanik terbaik ditentukan oleh SUM(srvt_wodetail.jasa) "
                 "pada faktur non-batal.")]
    # Tepat satu definisi menyebut ukuran -> gate ranking.basis tidak menyala.
    assert unresolved_choice({}, tanya, schema={"tables": {}},
                             runtime_kb=satu) is None

    naratif = [item("Mekanik terbaik adalah mekanik yang paling diandalkan "
                    "menurut penilaian kepala bengkel.")]
    assert "terbaik" in unresolved_choice({}, tanya, schema={"tables": {}},
                                          runtime_kb=naratif).lower()

    # Tanpa KB sama sekali, perilaku lama harus utuh.
    assert "terbaik" in unresolved_choice({}, tanya, schema={"tables": {}},
                                          runtime_kb=None).lower()


def test_dua_dasar_peringkat_sah_tetap_ditanyakan():
    """Dua definisi sama-sama menyebut dasar peringkat -> pilihan milik pengguna."""
    from app.services.vanna_request_state import unresolved_choice
    items = [
        {"id": "glossary:0", "jenis": "glosarium", "judul": "mekanik terbaik",
         "tabel": ["srvt_wodetail"], "sumber": "merged_tenant_global_kb",
         "isi": "Mekanik terbaik = pendapatan jasa tertinggi, "
                "SUM(srvt_fakturdetail.subtotal) dengan jenis=3."},
        {"id": "glossary:1", "jenis": "glosarium", "judul": "mekanik terbaik",
         "tabel": ["srvt_wo"], "sumber": "merged_tenant_global_kb",
         "isi": "Mekanik terbaik = jumlah pekerjaan terbanyak, "
                "COUNT(DISTINCT srvt_wo.nomor)."},
    ]
    assert "terbaik" in unresolved_choice(
        {}, "mekanik terbaik siapa tahun 2024?", schema={"tables": {}},
        runtime_kb=items).lower()


def test_ukuran_subjek_bukan_dasar_peringkat_tidak_menutup_gate():
    """KB nyata memuat 'pendapatan jasa per mekanik', bukan definisi 'mekanik terbaik'.

    Menyimpulkan 'terbaik = pendapatan jasa tertinggi' dari definisi ukuran adalah
    tebakan, bukan definisi admin, jadi gate harus tetap terbuka.
    """
    from app.services.vanna_request_state import unresolved_choice
    items = [
        {"id": "glossary:0", "jenis": "glosarium",
         "judul": "Pendapatan jasa per mekanik pada faktur",
         "tabel": ["srvt_fakturdetail"], "sumber": "verified_reporting_view_mapping",
         "isi": "Untuk pendapatan jasa per mekanik gunakan "
                "SUM(srvt_fakturdetail.subtotal) dengan jenis=3, kode mekanik detail."},
    ]
    assert "terbaik" in unresolved_choice(
        {}, "mekanik terbaik siapa tahun 2024?", schema={"tables": {}},
        runtime_kb=items).lower()
