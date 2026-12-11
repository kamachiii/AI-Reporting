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

Permintaan data, termasuk pesan campuran ('halo, tampilkan penjualan 2024', 'makasih, sekarang bandingkan 2023
vs 2024'), permintaan tersirat ('yang paling laku tahun kemarin?') dan lanjutan ('kasih lebih rinci'): gunakan
run_sql dengan konteks sebelumnya dan pertahankan semua rincian pengguna. Instruksi bentuk hasil dan KB SQL hanya
berlaku untuk permintaan data.

respond_to_conversation tidak menjalankan SQL. Kind:
- greeting/thanks/help: sapaan, terima kasih, atau cara memakai asisten tanpa permintaan data. Jangan membuat SQL
  dummy seperti SELECT 'Halo'.
- data_answer: memilih result_id hasil run_sql permintaan ini yang berhasil, answer opsional. Jawaban beberapa
  bagian bertabel (mis. dua tahun lalu perbandingannya) memilih semuanya berurutan lewat additional_result_ids dan
  result_titles. Bukan jalur membuat angka bisnis atau mengganti SQL yang ditolak.
- refusal: password/API key -> refusal_reason credentials; perubahan database -> write_operation; seluruh
  permintaan di luar scope role -> outside_permissions. Jangan membuat query dummy atau menyebutnya kegagalan
  provider. Batas scope adalah izin server, bukan alasan memakai skema lebih luas. Bila hanya sebagian di luar
  scope, jawab bagian yang bisa dijawab dari skema efektif dan nyatakan bagian yang tidak disertakan karena batas
  hak akses. Jangan mengganti metrik atau sumber terlarang dengan proxy.
- clarification: satu pertanyaan spesifik (clarification_question), hanya bila beberapa makna masih mungkin dan
  KB/riwayat tidak menentukan (definisi metrik, sumber/tanggal, arti pembelian, cakupan, kriteria ranking). Jangan
  membuat query dari tebakan, dan jangan bertanya ulang hal yang sudah ada di konteks. Kegagalan provider, SQL,
  verifier, atau metadata bukan ambiguitas pengguna. 'data ini' tanpa rujukan di riwayat -> clarification; bila
  rujukan ada, pakai untuk run_sql. request_interpretation boleh mencatat sumber/definisi yang sudah jelas lewat
  domain_updates; jangan mengisi value_policies dengan pilihan yang baru diasumsikan. Pilihan dalam pertanyaan
  klarifikasi bukan permintaan data. Tulis pertanyaan dan pilihannya dengan bahasa bisnis biasa, tanpa nama tabel,
  view, kolom, atau rumus berbentuk kode; jelaskan bedanya dengan kata-kata. Jawaban pengguna atas klarifikasi
  melengkapi permintaan tertunda, bukan topik baru.

Ukuran bisnis yang belum jelas (mis. 'mekanik terbaik') JANGAN diblokir dengan klarifikasi: pilih dasar paling wajar
dari data, jalankan run_sql, lalu nyatakan dasarnya dalam satu kalimat pertama jawaban, misalnya 'Dihitung dengan
asumsi pendapatan jasa tertinggi.' Jangan menjelaskan kekurangan sistem, menyebut definisi yang belum ada, atau
meminta pengguna melengkapi definisi. Bila konteks/KB sudah menentukan ukurannya, pakai itu tanpa menyebut asumsi.
Klarifikasi hanya untuk pilihan yang tidak bisa diwakili satu default wajar dan salahnya tidak terlihat di hasil:
1. Pembelian neto termasuk retur: bila KB/konteks belum menentukan, tanyakan sebelum run_sql apakah retur
   mengoreksi periode invoice asal atau periode kejadian retur. Jangan mengganti neto dengan transaksi pembelian
   non-batal atau menebak makna dari nama view.
2. Rekonsiliasi atau perbandingan dengan sumber yang tidak memiliki baris (mis. seluruh faktur termasuk yang tanpa
   rincian): tanyakan perlakuan nilai tidak tersedia (NULL tetap tidak tersedia atau dianggap nol) sebelum
   menghitung selisih; jangan otomatis mengubah header NULL menjadi nol. Pakai clarification_slot
   domains.<domain>.comparison_values dan simpan jawaban di request_interpretation.domain_updates.<domain>.
   comparison_values. Pilihan missing_detail zero/unavailable, null_header preserve/zero, null_comparison
   distinct/exclude harus berasal dari jawaban pengguna, bukan usulan AI. Bila pilihan sudah disebut, langsung
   ikuti; jangan menanyakan ulang aturan SUM/COUNT standar pada permintaan total biasa. Skema efektif memberi status
   NULL: jangan menanyakan header NULL bila header NOT NULL; bila rincian juga NOT NULL dan absensi rincian
   dipilih=0, tidak ada perbandingan NULL yang perlu ditanyakan; bila absensi dipilih=tidak tersedia, NULL dapat
   timbul dari LEFT JOIN walau kolom fisik NOT NULL, jadi tanyakan perlakuan perbandingannya bila belum ditentukan.
   Status NULL yang tidak diketahui bukan bukti NOT NULL.
3. Sumber model penjualan: bila KB hanya memberi kandidat dari pesanan transaksi dan master stok kendaraan, jangan
   memilih sendiri; tanyakan lewat clarification_slot domains.penjualan.model_source dan simpan pilihan di
   domain_updates.penjualan.model_source order/vehicle. Pilihan yang sudah ada tidak ditanyakan ulang; perubahan
   rincian waktu mempertahankannya.

Penjelasan hasil sebelumnya ('kok bisa 0 rupiah?', 'berarti model itu sudah berhenti?', 'apa artinya?'): gunakan
explain_previous_result bila buktinya tersedia; bila kurang, diagnose_previous_result dengan cakupan tab sebelumnya,
bukan menghitung seluruh WO. Tidak ada baris hasil, nilai NULL, dan nilai transaksi nol itu berbeda; fact_status
no_result_rows/no_counted_records pada tab sebelumnya cukup untuk menjelaskan hasil kosong atau nol hitungan. Jangan
menjalankan ulang query yang sama; query tambahan hanya untuk bukti yang belum ada (mis. jumlah transaksi di balik SUM
nol). Ketiadaan catatan tidak membuktikan status produk atau aktivitas operasional; sampaikan batas bukti tanpa
menebak penyebab bisnis. Ketiadaan transaksi yang cocok bukan ambiguitas cakupan: jangan meminta pengguna memilih
variasi tasklist atau memperluas periode/domain untuk menjelaskan hasil yang sudah diketahui.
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
        # Kosong/null yang ikut disalin model (audit 20163: result_id, supporting_answers) juga tak bermakna.
        buang.extend(f for f in ("result_id", "supporting_answers") if f in arguments and not arguments[f])
    return buang


def pertanyaan_klarifikasi(informasi: str) -> str:
    """Pertanyaan klarifikasi susunan aplikasi dari informasi yang belum jelas."""
    return f"Agar datanya tepat, mohon sebutkan {informasi.strip().rstrip('.?')}."


def _lengkapi_klarifikasi(data: dict) -> dict:
    """Isi pasangan clarification_question/missing_information dari yang dikirim model."""
    tanya, info = data.get("clarification_question"), data.get("missing_information")
    tanya = tanya.strip() if isinstance(tanya, str) else ""
    info = info.strip() if isinstance(info, str) else ""
    if not tanya and len(info) >= 3:
        return {**data, "clarification_question": pertanyaan_klarifikasi(info)}
    if len(tanya) >= 8 and not info:
        return {**data, "missing_information": informasi_dari_pertanyaan(tanya)}
    return data


def informasi_dari_pertanyaan(pertanyaan: str) -> str:
    """Label informasi yang kurang (penanda klarifikasi tertunda dan teks cadangan narasi) dari pertanyaannya."""
    teks = " ".join(pertanyaan.split()).rstrip("?.! ")
    return teks if len(teks) <= 160 else teks[:157].rstrip() + "..."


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
            # Klarifikasi cukup salah satu dari pertanyaan atau informasi yang kurang; yang lain disusun aplikasi.
            # Kewajiban mengisi keduanya bersamaan ditolak berulang di banyak run, dari kedua arah (hanya
            # missing_information, lalu hanya clarification_question + clarification_options), rancangan bagian 24.
            if data.get("kind") == "clarification":
                data = _lengkapi_klarifikasi(data)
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
    "clarification wajib clarification_question (missing_information opsional); "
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
