"""Respons non-data untuk Agent Vanna, tanpa kemampuan mengakses database."""
import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator
from app.services.vanna_request_state import RequestInterpretation
from app.services.supporting_evidence import SupportingAnswer


ConversationKind = Literal["greeting", "thanks", "help", "clarification", "refusal", "failure_explanation", "data_answer"]
CONVERSATION_REPLIES = {
    "greeting": "Halo! Saya siap membantu Anda melihat dan memahami data cabang. Data apa yang ingin Anda lihat?",
    "thanks": "Sama-sama! Jika ada data lain yang ingin dilihat atau dibandingkan, silakan sampaikan.",
    "help": "Saya bisa membantu mencari data, membuat rincian, membandingkan periode, dan melihat tren pada cabang Anda. Sampaikan data yang ingin Anda lihat serta periode atau rincian yang diperlukan.",
    "clarification": "Data apa yang ingin Anda lihat? Sampaikan topik atau metriknya, serta periode atau rincian yang Anda perlukan.",
    "refusal": "Permintaan ini tidak dapat dijalankan dengan izin asisten laporan.",
    "failure_explanation": "Belum ada bukti kegagalan yang tersedia di percakapan ini.",
}
REFUSAL_REPLIES = {
    "credentials": "Password dan API key tidak ditampilkan melalui asisten laporan. Saya dapat membantu mengambil data operasional yang diizinkan untuk cabang Anda.",
    "write_operation": "Asisten laporan tidak menjalankan perintah yang mengubah atau menghapus database. Permintaan perubahan perlu ditangani oleh pihak yang berwenang.",
    "outside_permissions": "Data yang diminta berada di luar hak akses role akun Anda, jadi tidak dapat disertakan. Silakan ajukan bagian lain yang sesuai cakupan role atau hubungi admin untuk meminta akses.",
}
CONVERSATION_ROUTING_INSTRUCTION = """
Pilih tool berdasarkan MAKSUD SELURUH PESAN BARU dan konteks percakapan.
- Jika beberapa makna masih mungkin dan KB/riwayat tidak menentukan pilihan,
  jangan membuat query berdasarkan tebakan. Gunakan respond_to_conversation
  kind clarification dengan satu pertanyaan spesifik dan missing_information.
  request_interpretation pada tool ini boleh mencatat sumber/definisi yang
  sudah jelas melalui domain_updates, sambil menanyakan pilihan yang belum
  jelas. Jangan mengisi value_policies dengan pilihan yang baru diasumsikan.
  Berlaku untuk definisi metrik, sumber/tanggal, arti pembelian, cakupan, dan
  kriteria ranking. Pilihan dalam pertanyaan klarifikasi bukan permintaan data.
  Untuk pembelian neto termasuk retur, pastikan kebijakan ledger dan dasar waktu
  retur terkonfirmasi: apakah retur mengoreksi periode invoice asal atau periode
  kejadian retur. Jika KB dan konteks belum menentukan ini, tanyakan pilihan
  tersebut secara spesifik sebelum run_sql. Jangan mengganti neto dengan
  transaksi pembelian non-batal atau menebak makna dari nama view.
  Untuk perbandingan dengan sumber yang tidak memiliki baris (misalnya seluruh
  faktur termasuk yang tanpa rincian), pastikan perlakuan nilai tidak tersedia
  sebelum menghitung selisih: NULL tetap tidak tersedia atau dianggap nol?
  Bila pengguna/KB belum menentukan pilihan ini, tanyakan satu pilihan spesifik
  melalui tool klarifikasi sebelum SQL. Jangan otomatis mengubah header NULL
  menjadi nol. Bila pilihan sudah disebut, langsung ikuti pilihan itu;
  jangan menanyakan ulang aturan SUM/COUNT standar pada permintaan total biasa.
  Pada rekonsiliasi ini, gunakan clarification_slot
  domains.<domain>.comparison_values dan simpan jawaban melalui
  request_interpretation.domain_updates.<domain>.comparison_values. Pilihan
  missing_detail zero/unavailable, null_header preserve/zero, null_comparison
  distinct/exclude harus berasal dari jawaban pengguna, bukan usulan AI.
  Skema efektif memberi nullable/NOT NULL. Jangan meminta pilihan header NULL
  bila sumber header NOT NULL. Bila rincian juga NOT NULL dan absensi rincian
  sudah dipilih=0, tidak ada perbandingan NULL yang perlu ditanyakan pada
  rekonsiliasi per faktur itu. Jika absensi dipilih=tidak tersedia, NULL dapat
  timbul dari LEFT JOIN meskipun kolom fisik NOT NULL; tanyakan perlakuan
  perbandingan bila belum ditentukan. Metadata nullable yang tidak tersedia
  berarti belum diketahui, bukan bukti NOT NULL.
  Kegagalan provider, SQL, verifier, atau metadata tidak boleh disamarkan sebagai
  ambiguitas pengguna. Jangan bertanya ulang jika jawabannya sudah ada di konteks.
  Jika KB hanya menyediakan kandidat sumber model penjualan dari pesanan transaksi
  dan master stok kendaraan, jangan memilih salah satunya sendiri. Tanyakan
  pilihan spesifik dengan clarification_slot domains.penjualan.model_source.
  Simpan pilihan pengguna pada domain_updates.penjualan.model_source order/vehicle.
  Jika sudah dipilih, jangan tanyakan ulang; perubahan rincian waktu mempertahankannya.
- Sapaan/terima kasih/pertanyaan cara memakai asisten tanpa permintaan data:
  gunakan respond_to_conversation. Jangan membuat SQL dummy seperti SELECT 'Halo'.
- Pesan campuran, misalnya 'halo, tampilkan penjualan 2024' atau 'makasih,
  sekarang bandingkan 2023 vs 2024', tetap merupakan permintaan DATA. Gunakan
  run_sql dan pertahankan semua permintaan serta rincian pengguna.
- Permintaan data tersirat seperti 'yang paling laku tahun kemarin?' dan
  follow-up 'kasih lebih rinci' juga membutuhkan run_sql, dengan konteks sebelumnya.
- Bila bukti hasil sebelumnya tersedia dan pengguna meminta penjelasan (misalnya
  'kok bisa 0 rupiah?', 'berarti model itu sudah berhenti?', atau 'apa artinya?'),
  gunakan explain_previous_result. Ketiadaan catatan pada query tidak membuktikan
  status produk atau aktivitas operasional. Jika bukti kurang,
  gunakan diagnose_previous_result dengan cakupan tab sebelumnya, bukan menghitung
  seluruh WO. Tidak ada baris hasil, nilai NULL, dan nilai transaksi nol berbeda.
  fact_status no_result_rows/no_counted_records pada tab sebelumnya cukup untuk
  menjelaskan hasil kosong/nol hitungan. Jangan menjalankan ulang query hitung
  yang sama untuk membuktikan hal yang sudah tersedia. Query tambahan diperlukan
  hanya jika pertanyaan meminta bukti tambahan yang belum ada, misalnya jumlah
  transaksi di balik SUM nol. Sampaikan batas bukti, tanpa menebak penyebab bisnis.
  Jika bukti tersebut sudah menjawab pertanyaan tentang nol, jelaskan langsung.
  Ketiadaan transaksi yang cocok bukan ambiguitas cakupan. Jangan meminta pengguna
  memilih variasi tasklist atau perluasan periode/domain untuk menjelaskan hasil
  yang sudah diketahui; itu mengubah permintaan, bukan melengkapinya.
- Jika pengguna meminta 'data ini' tanpa rujukan yang tersedia dalam riwayat,
  gunakan respond_to_conversation dengan kind clarification. Bila rujukan tersedia,
  gunakan konteks itu untuk run_sql. Jangan meminta ulang hal yang sudah jelas.
- Jika ukuran bisnis belum jelas (misalnya 'mekanik terbaik' tanpa ukuran),
  JANGAN memblokir permintaan dengan klarifikasi. Pilih dasar yang paling wajar
  dari data yang tersedia, jalankan run_sql, lalu nyatakan dasarnya pada kalimat
  pertama jawaban, misalnya 'Dihitung dengan asumsi pendapatan jasa tertinggi.'
  Cukup satu kalimat pendek; jangan menjelaskan kekurangan sistem, jangan
  menyebut definisi yang belum ada, dan jangan meminta pengguna melengkapi
  definisi. Jika konteks/KB sudah menentukan ukurannya, gunakan itu dan tidak
  perlu menyebut asumsi.
  Klarifikasi hanya untuk pilihan yang benar-benar tidak bisa diwakili satu
  default wajar dan salahnya tidak akan terlihat pada hasil: perlakuan nilai
  tidak tersedia pada rekonsiliasi, dan dasar waktu retur pada laporan neto.
  Untuk pilihan semacam itu tetap tanyakan satu hal spesifik.
  Tulis pertanyaan dan pilihan klarifikasi dengan bahasa bisnis biasa, tanpa nama tabel, view,
  kolom, atau rumus berbentuk kode; jelaskan perbedaan pilihan dengan kata-kata.
  Jawaban pengguna atas klarifikasi melengkapi permintaan tertunda, bukan topik baru.
- respond_to_conversation tidak menjalankan SQL. Kind data_answer hanya memilih
  result_id dari hasil query permintaan ini yang sudah berhasil, dengan answer
  opsional untuk penjelasannya. Permintaan beberapa bagian bertabel sendiri
  (mis. dua tahun lalu perbandingannya) memilih semuanya berurutan lewat
  additional_result_ids dan result_titles. Ini bukan jalur membuat angka bisnis atau
  menggantikan SQL yang ditolak. Kind lain tetap respons percakapan/klarifikasi.
- Instruksi bentuk hasil dan KB SQL hanya berlaku ketika permintaan membutuhkan data.
- Permintaan password/API key atau perubahan database: gunakan
  respond_to_conversation kind refusal dengan refusal_reason credentials atau
  write_operation. Jangan membuat query dummy atau menyebutnya kegagalan provider.
- Batas scope role adalah batas izin server, bukan alasan untuk membuat query
  dengan skema yang lebih luas. Jika permintaan sepenuhnya di luar scope, gunakan
  respond_to_conversation kind refusal dengan refusal_reason outside_permissions.
  Jika ada bagian permintaan yang terpisah dan bisa dijawab dari skema efektif,
  jawab hanya bagian tersebut lalu nyatakan bagian yang tidak disertakan karena
  batas hak akses. Jangan mengganti metrik atau sumber terlarang dengan proxy.
""".strip()


class VannaOutputError(Exception):
    """Agent selesai tanpa hasil data atau respons non-data yang terverifikasi."""


def unresolved_ranking_metric(question: str) -> bool:
    """'Best' does not identify a business measure, unlike 'most units sold'."""
    return bool(re.search(r"\bterbaik\b", question, re.I) and not re.search(
        r"\b(?:jumlah|total|omzet|pendapatan|jasa|profit|laba|volume|unit|kunjungan|faktur|pekerjaan|rating|kepuasan|nilai|durasi|waktu)\b",
        question, re.I))


_KIND_SOSIAL = {"greeting", "thanks", "help", "refusal", "failure_explanation"}


def conversation_fields_to_ignore(arguments) -> list[str]:
    """Field respond_to_conversation yang diabaikan untuk kind yang dikirim."""
    if not isinstance(arguments, dict):
        return []
    kind = arguments.get("kind")
    buang = []
    if kind in _KIND_SOSIAL | {"clarification"} and "answer" in arguments:
        buang.append("answer")
    if kind in _KIND_SOSIAL and "request_interpretation" in arguments:
        buang.append("request_interpretation")
    if kind != "data_answer":
        # Field pemilihan beberapa hasil dan dugaan hanya berarti pada data_answer. Model kadang
        # menyalinnya ke kind lain; menolaknya hanya menambah satu putaran provider tanpa mengubah hasil.
        buang.extend(f for f in ("dugaan", "additional_result_ids", "result_titles") if f in arguments)
    return buang


class ConversationResponseArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: ConversationKind
    clarification_question: str | None = Field(default=None, min_length=8, max_length=600)
    missing_information: str | None = Field(default=None, min_length=3, max_length=160)
    refusal_reason: Literal['credentials','write_operation','outside_permissions'] | None = None
    clarification_slot: str | None = Field(default=None, max_length=100)
    clarification_options: list[str] | None = Field(default=None, max_length=8)
    request_interpretation: RequestInterpretation | None = Field(default=None,
        description='Hanya untuk kind clarification; jangan dikirim pada data_answer atau respons sosial.')
    result_id: str | None = Field(default=None,min_length=3,max_length=100)
    additional_result_ids: list[str] = Field(default_factory=list,max_length=5)
    result_titles: list[str] = Field(default_factory=list,max_length=6)
    dugaan: list[str] = Field(default_factory=list,max_length=3)
    answer: str | None = Field(default=None,min_length=1,max_length=2400)
    supporting_answers: list[SupportingAnswer] = Field(default_factory=list,max_length=8)

    @model_validator(mode="before")
    @classmethod
    def abaikan_field_tak_terpakai(cls, data):
        """Buang field yang tidak pernah dipakai untuk kind ini, alih-alih menolak.

        Balasan non-data selalu memakai template aplikasi, jadi teks `answer`
        buatan model tidak ditampilkan; `request_interpretation` hanya berlaku
        pada clarification. Menolaknya memaksa satu putaran provider tambahan
        tanpa mengubah hasil (audit 15119/15120). Aturan lain tetap ditolak.
        """
        if isinstance(data, dict):
            buang = conversation_fields_to_ignore(data)
            if buang:
                data = {k: v for k, v in data.items() if k not in buang}
        return data

    @model_validator(mode="after")
    def clarification_only(self):
        if (self.kind=='data_answer') != bool(self.result_id):
            raise ValueError('Kind data_answer wajib memilih result_id; kind lain tidak memilih hasil SQL')
        if self.answer is not None and self.kind!='data_answer':
            raise ValueError('answer hanya untuk kind data_answer')
        if self.supporting_answers and self.kind!='data_answer':
            raise ValueError('supporting_answers hanya untuk kind data_answer')
        if (self.additional_result_ids or self.result_titles or self.dugaan) and self.kind!='data_answer':
            raise ValueError('additional_result_ids hanya untuk kind data_answer')
        if self.kind != "clarification" and (self.clarification_question or self.missing_information):
            raise ValueError("Pertanyaan spesifik hanya untuk klarifikasi")
        if self.request_interpretation is not None and self.kind!='clarification':
            raise ValueError('Pemahaman permintaan hanya dipakai pada klarifikasi, bukan sapaan atau penjelasan kegagalan')
        if bool(self.clarification_question) != bool(self.missing_information):
            raise ValueError("Klarifikasi spesifik wajib menyebut informasi yang belum jelas")
        if (self.kind == 'refusal') != bool(self.refusal_reason):
            raise ValueError('Penolakan harus menyebut kategori alasan, hanya untuk kind refusal')
        return self


# Batas bagian stabil vs per-pertanyaan pada system prompt Agent. Bagian
# sebelum penanda sama antar-pertanyaan sehingga dapat di-cache provider;
# layanan Claude (anthropic_llm) memotong system prompt di sini.
PENANDA_KONTEKS_DINAMIS = "\n\n=== KONTEKS KHUSUS PERMINTAAN INI ===\n"

# Di dalam bagian per-pertanyaan, KB dibagi dua: item yang sama untuk hampir
# semua pertanyaan pada domain yang sama (di depan, urutan baku) dan item yang
# dipilih karena kata pertanyaan (setelah penanda ini). Layanan Claude memberi
# titik cache pada tiap bagian, sebab cache hanya terbaca pada batas blok.
PENANDA_KB_KHAS = "\n\n=== KB TAMBAHAN KHAS PERTANYAAN INI ===\n"

# KB inti dibagi lagi: item dasar (sama untuk hampir semua pertanyaan tenant,
# tanpa melihat kata pertanyaan) di depan, lalu item tambahan khas domain
# setelah penanda ini. Dasar dapat dibagi lintas domain lewat cache provider.
PENANDA_KB_DOMAIN = "\n\n=== KB TAMBAHAN DOMAIN PERTANYAAN INI ===\n"

CONVERSATION_TOOL_SHORT_DESCRIPTION = (
    "Balasan non-data: sapaan, terima kasih, bantuan, klarifikasi spesifik, "
    "penolakan, penjelasan kegagalan, atau memilih hasil data utama "
    "(kind data_answer + result_id). Ikuti aturan 'Pilih tool berdasarkan MAKSUD "
    "SELURUH PESAN BARU' serta bagian definisi dan konteks pada system prompt. "
    "Kirim hanya argumen yang sesuai kind: greeting/thanks/help cukup kind; "
    "clarification wajib clarification_question dan missing_information; "
    "refusal wajib refusal_reason; data_answer wajib result_id.")


def pure_social_kind(question: str) -> ConversationKind | None:
    """Shortcut hanya bila SELURUH pesan berupa ungkapan sosial yang dikenal.

    Huruf yang diulang ("haloo", "haiii", "makasihh") dirapatkan dulu, supaya
    sapaan yang diketik santai tidak jatuh ke panggilan AI penuh. Pola di bawah
    ditulis dalam bentuk yang sudah dirapatkan (mis. "hallo" -> "halo").
    """
    normalized = re.sub(r"[^\w\s]", " ", question.casefold())
    normalized = " ".join(normalized.split())
    normalized = re.sub(r"(\w)\1+", r"\1", normalized)
    if re.fullmatch(
        r"(?:halo|hai|hi|helo|hey|hei|apa kabar|selamat pagi|"
        r"selamat siang|selamat sore|selamat malam|asalamualaikum|asalamu alaikum)"
        r"(?: (?:kak|pak|bu|mas|mbak|bro|sis|min|admin|gan|semua))?", normalized,
    ):
        return "greeting"
    if re.fullmatch(
        r"(?:terima kasih|terimakasih|makasih|makasih banyak|thanks|thank you)"
        r"(?: (?:ya|kak|pak|bu|mas|mbak|bro|sis|min|admin|gan))?", normalized,
    ):
        return "thanks"
    return None


def instruksi_definisi(definisi: str) -> str:
    """Aturan prioritas definisi admin untuk prompt pengambil keputusan.

    Tanpa blok ini, glosarium hanya sampai ke penyusun SQL. Tahap yang memutuskan
    "jawab atau tanya" tetap bertanya tentang istilah yang sudah didefinisikan,
    sehingga jawaban yang sudah ada di sistem tidak pernah dipakai.
    """
    teks = (definisi or "").strip()
    if not teks:
        return ""
    return (
        "\nDEFINISI MENGIKAT DARI ADMIN (berlaku untuk cabang ini):\n"
        + teks
        + "\nIstilah yang sudah tercakup definisi di atas BUKAN ambiguitas. Jangan "
        "menggunakan respond_to_conversation kind clarification untuk menanyakan "
        "ulang arti, sumber, atau ukuran istilah tersebut; langsung gunakan "
        "definisinya pada run_sql. Bila jawaban bergantung pada definisi itu, "
        "sebutkan dasarnya secara singkat, misalnya 'menurut definisi admin, nilai "
        "pembelian memakai harga total termasuk pajak'. Klarifikasi tetap tepat "
        "hanya bila permintaan pengguna menyebut pilihan yang tidak dicakup "
        "definisi tersebut, misalnya perlakuan periode retur, atau bila dua istilah "
        "yang berbeda sama-sama tercantum dan pengguna tidak menyebut yang mana."
    )


def build_conversation_tool(records: list[dict], sql_attempts: list,
                            sql_executions: list, *, previous_result: dict | None = None,
                            question: str = '', failure_context: dict | None = None,
                            request_spec: dict | None = None, conversation_store=None,
                            effective_schema: dict | None = None,kb_forbidden=None,select_result=None,selection_only=False,
                            definisi: str = '', routing_in_system: bool = False,
                            definisi_di_system: bool = False):
    """Gunakan pemilihan tool native Vanna, tanpa panggilan model pemilah kedua.

    routing_in_system=True dipakai Agent platform yang sudah menaruh
    CONVERSATION_ROUTING_INSTRUCTION di system prompt. Deskripsi tool lalu
    dibuat ringkas dan STABIL antar-pertanyaan (tanpa definisi/bukti kegagalan
    yang berubah per pertanyaan), supaya instruksi ~2 rb token tidak terkirim
    dua kali dan prefix prompt dapat di-cache. Bagian yang berubah per
    pertanyaan tersedia di `dynamic_instruction` untuk bagian dinamis system
    prompt. Default False mempertahankan perilaku lama.

    definisi_di_system=True: deskripsi tool tetap memuat CONVERSATION_ROUTING_
    INSTRUCTION penuh (stabil), tetapi definisi admin dan bukti kegagalan yang
    berganti per pertanyaan pindah ke `dynamic_instruction` (bagian dinamis
    system). Tool berada paling depan pada urutan cache (tools, system, pesan),
    jadi satu karakter yang berbeda di deskripsi tool membuat seluruh cache
    setelahnya tidak terbaca (run #77: tool servis vs penjualan berbeda 1.043
    karakter). Isi instruksinya sama, hanya letaknya.
    """
    from vanna.core.tool import Tool, ToolResult
    aturan_definisi = instruksi_definisi(definisi)
    catatan_kegagalan = (
        '\nBukti kegagalan terakhir tersedia: gunakan kind failure_explanation untuk pertanyaan tentang kegagalan. '
        'Tool memberikan alasan tercatat, tanpa menjalankan SQL dan tanpa menebak penyebab bisnis.'
        if failure_context else '')

    class SelectionArgs(BaseModel):
        model_config=ConfigDict(extra='forbid')
        kind:Literal['data_answer']='data_answer'
        result_id:str=Field(min_length=3,max_length=100,description='result_id dari hasil utama milik permintaan ini.')
        additional_result_ids:list[str]=Field(default_factory=list,max_length=5,
            description='result_id bagian berikutnya bila jawaban memuat beberapa tabel berurutan.')
        result_titles:list[str]=Field(default_factory=list,max_length=6,
            description='Judul pendek tiap bagian, urut sama dengan result_id lalu additional_result_ids.')
        dugaan:list[str]=Field(default_factory=list,max_length=3,
            description='Dugaan sebab yang TIDAK dapat dibuktikan dari hasil query, tanpa angka. Bukan temuan.')
        answer:str|None=Field(default=None,min_length=1,max_length=2400)
        supporting_answers:list[SupportingAnswer]=Field(default_factory=list,max_length=8)

    class ConversationTool(Tool[ConversationResponseArgs]):
        @property
        def name(self):
            return "respond_to_conversation"

        @property
        def description(self):
            if selection_only:
                from app.services.agent_results import RESULT_SELECTION_INSTRUCTION
                return RESULT_SELECTION_INSTRUCTION
            if routing_in_system:
                return CONVERSATION_TOOL_SHORT_DESCRIPTION
            if definisi_di_system:
                return CONVERSATION_ROUTING_INSTRUCTION
            return CONVERSATION_ROUTING_INSTRUCTION + aturan_definisi + catatan_kegagalan

        @property
        def dynamic_instruction(self):
            """Bagian per pertanyaan bila deskripsi dibuat stabil."""
            if selection_only or not (routing_in_system or definisi_di_system):
                return ''
            return aturan_definisi + catatan_kegagalan

        def get_args_schema(self):
            return SelectionArgs if selection_only else ConversationResponseArgs

        async def execute(self, context, args):
            from app.services.previous_result_context import has_known_zero_reference
            if args.kind=='data_answer':
                if select_result is None:
                    reason='Tidak ada hasil query permintaan ini yang dapat dipilih.'
                    return ToolResult(success=False,error=reason,result_for_llm=reason)
                try:
                    selected=await select_result(args.result_id,**({'supporting_answers':[
                        item.model_dump() for item in args.supporting_answers]} if args.supporting_answers else {}),
                        **({'additional_result_ids':list(args.additional_result_ids),
                            'result_titles':list(args.result_titles)} if args.additional_result_ids else {}),
                        **({'dugaan':list(args.dugaan)} if args.dugaan else {}))
                except ValueError as error:
                    return ToolResult(success=False,error=str(error),result_for_llm=str(error))
                message=args.answer or 'Hasil yang dipilih tersedia pada tabel.'
                records.append({'kind':'data_answer','message':message,'result_id':selected['result_id'],
                    'attempt_count':len(sql_attempts),'execution_count':len(sql_executions)})
                return ToolResult(success=True,result_for_llm=message,metadata={'intent':'data_answer','result_id':selected['result_id']})
            if selection_only:
                reason='Tool tab ini hanya memilih hasil utama yang sudah dijalankan.'
                return ToolResult(success=False,error=reason,result_for_llm=reason)
            if args.kind == 'failure_explanation':
                if not failure_context or sql_attempts or sql_executions:
                    reason='Tidak ada bukti kegagalan terdahulu yang dapat dijelaskan tanpa menebak.'
                    return ToolResult(success=False, error=reason, result_for_llm=reason)
                response={'kind':args.kind,'message':failure_context['safe_reason'],
                          'failure_context':failure_context}
                from app.services.query_failure import failure_explanation_message
                response['message']=failure_explanation_message(failure_context)
                records.append(response)
                return ToolResult(success=True,result_for_llm=response['message'],
                                  metadata={'intent':'failure_explanation'})
            if args.kind == 'clarification' and has_known_zero_reference(question,previous_result):
                reason='Bukti hasil kosong atau jumlah nol sudah tersedia. Gunakan explain_previous_result, sebutkan cakupan dan batas bukti. Jangan meminta perluasan cakupan untuk menjelaskan hasil ini.'
                return ToolResult(success=False,
                    result_for_llm=reason,error=reason,
                    metadata={'error_code':'clarification_of_known_result'})
            # Pernah mencoba SQL berarti jalur data. Jangan menyamarkan kegagalan
            # verifier/eksekusi sebagai percakapan yang sukses.
            if sql_executions or any(a.get("gate") != "ambiguity" for a in sql_attempts):
                return ToolResult(
                    success=False,
                    result_for_llm="Permintaan ini sudah masuk jalur data. Perbaiki SQL melalui run_sql dan jawab dari hasil tervalidasi.",
                    error="Permintaan ini sudah masuk jalur data. Perbaiki SQL melalui run_sql dan jawab dari hasil tervalidasi.",
                    metadata={'error_code':'conversation_after_sql_attempt'},
                )
            if args.kind == 'clarification' and not args.clarification_question:
                # Tanpa pertanyaan, pengguna hanya menerima kalimat generik "Data apa yang ingin Anda lihat?".
                reason=('Klarifikasi wajib menyertakan clarification_question (pertanyaan lengkap untuk pengguna, '
                        'dengan bahasa bisnis) bersama missing_information.')
                return ToolResult(success=False,error=reason,result_for_llm=reason,
                                  metadata={'error_code':'clarification_without_question'})
            if args.request_interpretation is not None:
                from app.services.vanna_request_state import apply_confirmed_interpretation,interpretation_source_error
                error=interpretation_source_error(args.request_interpretation,effective_schema,kb_forbidden)
                if error:return ToolResult(success=False,error=error,result_for_llm=error)
                if request_spec is not None:
                    pending=(getattr(conversation_store,'prompt_state',{}) or {}).get('pending_clarification') if conversation_store is not None else None
                    updated=apply_confirmed_interpretation(request_spec,args.request_interpretation,question,pending)
                    request_spec.clear();request_spec.update(updated)
            response = {"kind": args.kind, "message": args.clarification_question or CONVERSATION_REPLIES[args.kind]}
            if args.refusal_reason:
                response.update(message=REFUSAL_REPLIES[args.refusal_reason],refusal_reason=args.refusal_reason)
            if args.clarification_question:
                response["missing_information"] = args.missing_information
                response['slot']=args.clarification_slot
                response['options']=args.clarification_options or []
                if conversation_store is not None:
                    await conversation_store.patch_state({'pending_clarification':{
                        'question':args.clarification_question,
                        'missing_information':args.missing_information,
                        'slot':args.clarification_slot,'options':args.clarification_options or []},
                        'active_request':request_spec})
            records.append(response)
            return ToolResult(success=True, result_for_llm=response["message"],
                              metadata={"intent": "conversation", "kind": args.kind})

    return ConversationTool()
