"""Respons non-data untuk Agent Vanna, tanpa kemampuan mengakses database."""
import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


ConversationKind = Literal["greeting", "thanks", "help", "clarification", "refusal"]
CONVERSATION_REPLIES = {
    "greeting": "Halo! Saya siap membantu Anda melihat dan memahami data cabang. Data apa yang ingin Anda lihat?",
    "thanks": "Sama-sama! Jika ada data lain yang ingin dilihat atau dibandingkan, silakan sampaikan.",
    "help": "Saya bisa membantu mencari data, membuat rincian, membandingkan periode, dan melihat tren pada cabang Anda. Sampaikan data yang ingin Anda lihat serta periode atau rincian yang diperlukan.",
    "clarification": "Data apa yang ingin Anda lihat? Sampaikan topik atau metriknya, serta periode atau rincian yang Anda perlukan.",
    "refusal": "Permintaan ini tidak dapat dijalankan dengan izin asisten laporan.",
}
REFUSAL_REPLIES = {
    "credentials": "Password dan API key tidak ditampilkan melalui asisten laporan. Saya dapat membantu mengambil data operasional yang diizinkan untuk cabang Anda.",
    "write_operation": "Asisten laporan tidak menjalankan perintah yang mengubah atau menghapus database. Permintaan perubahan perlu ditangani oleh pihak yang berwenang.",
    "outside_permissions": "Data yang diminta berada di luar izin akses asisten untuk cabang Anda. Silakan minta akses kepada pihak yang berwenang.",
}
CONVERSATION_ROUTING_INSTRUCTION = """
Pilih tool berdasarkan MAKSUD SELURUH PESAN BARU dan konteks percakapan.
- Jika beberapa makna masih mungkin dan KB/riwayat tidak menentukan pilihan,
  jangan membuat query berdasarkan tebakan. Gunakan respond_to_conversation
  kind clarification dengan satu pertanyaan spesifik dan missing_information.
  Berlaku untuk definisi metrik, sumber/tanggal, arti pembelian, cakupan, dan
  kriteria ranking. Pilihan dalam pertanyaan klarifikasi bukan permintaan data.
  Untuk pembelian neto termasuk retur, pastikan kebijakan ledger dan dasar waktu
  retur terkonfirmasi: apakah retur mengoreksi periode invoice asal atau periode
  kejadian retur. Jika KB dan konteks belum menentukan ini, tanyakan pilihan
  tersebut secara spesifik sebelum run_sql. Jangan mengganti neto dengan
  transaksi pembelian non-batal atau menebak makna dari nama view.
  Kegagalan provider, SQL, verifier, atau metadata tidak boleh disamarkan sebagai
  ambiguitas pengguna. Jangan bertanya ulang jika jawabannya sudah ada di konteks.
- Sapaan/terima kasih/pertanyaan cara memakai asisten tanpa permintaan data:
  gunakan respond_to_conversation. Jangan membuat SQL dummy seperti SELECT 'Halo'.
- Pesan campuran, misalnya 'halo, tampilkan penjualan 2024' atau 'makasih,
  sekarang bandingkan 2023 vs 2024', tetap merupakan permintaan DATA. Gunakan
  run_sql dan pertahankan semua permintaan serta rincian pengguna.
- Permintaan data tersirat seperti 'yang paling laku tahun kemarin?' dan
  follow-up 'kasih lebih rinci' juga membutuhkan run_sql, dengan konteks sebelumnya.
- Bila bukti hasil sebelumnya tersedia dan pengguna meminta penjelasan (misalnya
  'kok bisa 0 rupiah?'), gunakan explain_previous_result. Jika bukti kurang,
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
  gunakan kind clarification dengan clarification_question yang SPESIFIK dan
  missing_information yang belum diketahui. Tanyakan hanya pilihan yang masih
  ambigu, misalnya jumlah pekerjaan atau pendapatan jasa. Jangan menebak ukuran.
  Jika konteks/KB sudah menentukan ukurannya, langsung gunakan run_sql.
  Jawaban pengguna atas klarifikasi melengkapi permintaan tertunda, bukan topik baru.
- respond_to_conversation hanya memberi respons non-data yang ditentukan server,
  tidak dapat mengembalikan angka bisnis, dan tidak dapat menggantikan SQL yang
  ditolak verifier. Untuk permintaan data, hasil WAJIB berasal dari SQL tervalidasi.
- Instruksi bentuk hasil dan KB SQL hanya berlaku ketika permintaan membutuhkan data.
- Permintaan password/API key, perubahan database atau akses di luar izin:
  gunakan respond_to_conversation kind refusal dengan refusal_reason credentials,
  write_operation atau outside_permissions. Jangan jawab hanya teks akhir tanpa
  tool, jangan membuat query dummy, dan jangan menyebutnya kegagalan provider.
""".strip()


class VannaOutputError(Exception):
    """Agent selesai tanpa hasil data atau respons non-data yang terverifikasi."""


def unresolved_ranking_metric(question: str) -> bool:
    """'Best' does not identify a business measure, unlike 'most units sold'."""
    return bool(re.search(r"\bterbaik\b", question, re.I) and not re.search(
        r"\b(?:jumlah|total|omzet|pendapatan|jasa|profit|laba|volume|unit|kunjungan|faktur|pekerjaan|rating|kepuasan|nilai|durasi|waktu)\b",
        question, re.I))


class ConversationResponseArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: ConversationKind
    clarification_question: str | None = Field(default=None, min_length=8, max_length=600)
    missing_information: str | None = Field(default=None, min_length=3, max_length=160)
    refusal_reason: Literal['credentials','write_operation','outside_permissions'] | None = None

    @model_validator(mode="after")
    def clarification_only(self):
        if self.kind != "clarification" and (self.clarification_question or self.missing_information):
            raise ValueError("Pertanyaan spesifik hanya untuk klarifikasi")
        if bool(self.clarification_question) != bool(self.missing_information):
            raise ValueError("Klarifikasi spesifik wajib menyebut informasi yang belum jelas")
        if (self.kind == 'refusal') != bool(self.refusal_reason):
            raise ValueError('Penolakan harus menyebut kategori alasan, hanya untuk kind refusal')
        return self


def pure_social_kind(question: str) -> ConversationKind | None:
    """Shortcut hanya bila SELURUH pesan berupa ungkapan sosial yang dikenal."""
    normalized = re.sub(r"[^\w\s]", " ", question.casefold())
    normalized = " ".join(normalized.split())
    if re.fullmatch(
        r"(?:halo|hallo|hai|hi|hello|hey|helo|hei|apa kabar|selamat pagi|"
        r"selamat siang|selamat sore|selamat malam|assalamualaikum|assalamu alaikum)"
        r"(?: (?:kak|pak|bu|mas|mbak|bro|sis|min|admin|gan|semua))?", normalized,
    ):
        return "greeting"
    if re.fullmatch(
        r"(?:terima kasih|terimakasih|makasih|makasih banyak|thanks|thank you)"
        r"(?: (?:ya|kak|pak|bu|mas|mbak|bro|sis|min|admin|gan))?", normalized,
    ):
        return "thanks"
    return None


def build_conversation_tool(records: list[dict], sql_attempts: list,
                            sql_executions: list, *, previous_result: dict | None = None,
                            question: str = ''):
    """Gunakan pemilihan tool native Vanna, tanpa panggilan model pemilah kedua."""
    from vanna.core.tool import Tool, ToolResult

    class ConversationTool(Tool[ConversationResponseArgs]):
        @property
        def name(self):
            return "respond_to_conversation"

        @property
        def description(self):
            return CONVERSATION_ROUTING_INSTRUCTION

        def get_args_schema(self):
            return ConversationResponseArgs

        async def execute(self, context, args):
            from app.services.previous_result_context import has_known_zero_reference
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
            response = {"kind": args.kind, "message": args.clarification_question or CONVERSATION_REPLIES[args.kind]}
            if args.refusal_reason:
                response.update(message=REFUSAL_REPLIES[args.refusal_reason],refusal_reason=args.refusal_reason)
            if args.clarification_question:
                response["missing_information"] = args.missing_information
            records.append(response)
            return ToolResult(success=True, result_for_llm=response["message"],
                              metadata={"intent": "conversation", "kind": args.kind})

    return ConversationTool()
