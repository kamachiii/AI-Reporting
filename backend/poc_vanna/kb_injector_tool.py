"""M8 - Custom tool & enhancer injeksi KB untuk Vanna 2.0 (API RESMI).

Latar belakang
--------------
POC sebelumnya (skenario A & B) gagal bukan karena Vanna-nya salah, melainkan karena
Vanna tidak pernah dibekali knowledge base domain. Modul ini menambal itu lewat dua
pintu RESMI yang sudah dikonfirmasi ada di M7 (`docs/POC-VANNA-API-EKSPLORASI.md`):

  1. `KBInjectorTool`     -> `vanna.core.tool.Tool`, didaftarkan lewat
                             `ToolRegistry.register_local_tool(...)`. LLM boleh
                             memanggilnya kapan pun; isi KB dikirim balik sebagai
                             `ToolResult.result_for_llm` (masuk ke konteks LLM).
  2. `KBInjectorEnhancer` -> `vanna.core.enhancer.LlmContextEnhancer`, dipasang lewat
                             parameter konstruktor `Agent(llm_context_enhancer=...)`.
                             Agent memanggilnya di `agent.py:604-616` SEBELUM panggilan
                             LLM pertama, sehingga KB dijamin ada di system prompt
                             tanpa bergantung pada keputusan LLM.

Keduanya memakai satu mesin retrieval yang sama (`kb_context.py`, hasil M6), jadi
tidak ada dua sumber kebenaran.

TIDAK ADA file di `vanna/core/...` yang diubah, dan tidak ada monkey-patching.

Catatan integritas
------------------
`kb_context.KB_FAKTA_GROUND_TRUTH` (angka jawaban) SENGAJA tidak pernah disuntikkan.
Yang disuntikkan hanya aturan, skema, glosarium, relasi, larangan, dan contoh SQL
approved — yaitu pengetahuan "BAGAIMANA", bukan "BERAPA".
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any, Optional

# Pastikan `kb_context` dapat diimpor walau script pemanggil berada di folder lain.
_DIR = Path(__file__).resolve().parent
if str(_DIR) not in sys.path:
    sys.path.insert(0, str(_DIR))

import kb_context  # noqa: E402

from pydantic import BaseModel, Field  # noqa: E402
from vanna.core.enhancer import LlmContextEnhancer  # noqa: E402
from vanna.core.tool import Tool, ToolContext, ToolResult  # noqa: E402
from vanna.core.user.models import User  # noqa: E402

NAMA_TOOL = "kb_domain_rules"

JUDUL_BLOK = "=== KNOWLEDGE BASE DOMAIN (DMS OTOMOTIF - DATABASE OPERASIONAL) ==="


# ---------------------------------------------------------------------------
# 1. Custom Tool — pintu yang bisa dipanggil LLM
# ---------------------------------------------------------------------------
class KBInjectorArgs(BaseModel):
    """Argumen tool: pertanyaan bisnis apa pun dari user."""

    pertanyaan: str = Field(
        description=(
            "Pertanyaan bisnis user apa adanya (bahasa Indonesia), misal "
            "'berapa total penjualan 2025'. Dipakai untuk memilih aturan domain, "
            "skema tabel, relasi, dan contoh SQL yang relevan."
        )
    )
    schema_offset: int = Field(default=0, ge=0, le=100000,
        description='Posisi halaman skema dari next_schema_offset hasil tool sebelumnya. Default 0.')
    schema_limit: int = Field(default=8, ge=1, le=20,
        description='Jumlah skema lengkap per halaman. Kolom setiap skema tidak dipotong.')


# Audit 30 hari (2026-11-20): semua 262 permintaan sukses memanggil tool KB
# paling banyak 1x; semua 11 permintaan dengan >=2 panggilan gagal karena
# model terus membuka halaman skema berikutnya sampai batas langkah habis.
MAKS_PANGGILAN_KB_DEFAULT = 2

INSTRUKSI_BATAS_KB = (
    "Batas pencarian KB untuk permintaan ini sudah tercapai; jangan memanggil "
    "kb_domain_rules lagi. Putuskan sekarang dengan konteks yang sudah ada: "
    "(1) run_sql bila tabel/kolom yang diizinkan dan sesuai sudah terlihat; "
    "(2) respond_to_conversation kind clarification dengan pertanyaan spesifik "
    "bila arti atau sumber data masih ambigu; atau (3) respond_to_conversation "
    "kind refusal dengan refusal_reason outside_permissions bila data yang "
    "diminta hanya tersedia di tabel di luar skema yang diizinkan.")


def maks_panggilan_kb() -> int:
    """Batas panggilan tool KB per permintaan (env VANNA_KB_TOOL_MAX_CALLS)."""
    import os
    try:
        nilai = int(os.getenv("VANNA_KB_TOOL_MAX_CALLS", MAKS_PANGGILAN_KB_DEFAULT))
    except (TypeError, ValueError):
        return MAKS_PANGGILAN_KB_DEFAULT
    return nilai if nilai >= 1 else MAKS_PANGGILAN_KB_DEFAULT


class KBInjectorTool(Tool[KBInjectorArgs]):
    """Mengembalikan potongan knowledge base domain yang relevan dengan pertanyaan.

    Tool ini TIDAK menyentuh database. Ia hanya membaca korpus KB hasil M6 dan
    mengembalikan teksnya sebagai `result_for_llm`.
    """

    def __init__(
        self,
        maks_item: int = kb_context.MAKS_ITEM_DEFAULT,
        catatan: Optional[list[dict[str, Any]]] = None,
        kecuali_jenis: Optional[set[str]] = None,
        runtime_items: Optional[list[dict]] = None,
    ) -> None:
        self.maks_item = maks_item
        self.catatan = catatan
        self.kecuali_jenis = kecuali_jenis
        self.runtime_items = runtime_items
        # Tool dibuat per permintaan (bangun_agent), jadi hitungan ini per
        # permintaan. Lihat MAKS_PANGGILAN_KB_DEFAULT.
        self.jumlah_panggilan = 0

    @property
    def name(self) -> str:
        return NAMA_TOOL

    @property
    def description(self) -> str:
        return (
            "Ambil aturan bisnis domain, skema tabel resmi, relasi JOIN, larangan, "
            "untuk sebuah pertanyaan. Gunakan jika konteks awal belum memuat "
            "definisi, kolom atau hubungan yang diperlukan. Tidak wajib dipanggil "
            "bila informasi sudah cukup. Jangan menebak mapping. Tool hanya "
            "membaca metadata cabang yang tersedia, bukan data transaksi."
            " Pencarian luas berhalaman; gunakan schema_offset berikutnya untuk "
            "melihat skema lain. Sebut nama tabel yang diperlukan secara spesifik."
        )

    def get_args_schema(self):  # type: ignore[override]
        return KBInjectorArgs

    async def execute(self, context: ToolContext, args: KBInjectorArgs) -> ToolResult:
        self.jumlah_panggilan += 1
        batas = maks_panggilan_kb()
        if self.jumlah_panggilan > batas:
            if self.catatan is not None:
                self.catatan.append({"sumber": "tool_limit", "pertanyaan": args.pertanyaan,
                                     "jumlah_item": 0, "ids": [], "panjang_teks": 0})
            return ToolResult(success=False, result_for_llm=INSTRUKSI_BATAS_KB,
                              error=INSTRUKSI_BATAS_KB,
                              metadata={"error_code": "kb_tool_limit", "batas": batas})
        terakhir = self.jumlah_panggilan == batas
        items = kb_context.ambil_kb_relevan(
            args.pertanyaan, maks=self.maks_item, kecuali_jenis=self.kecuali_jenis
        ) if self.runtime_items is None else self._runtime_retrieve(args.pertanyaan)
        page_metadata = {}
        if self.runtime_items is not None:
            schemas = [item for item in items if item['jenis'] == 'skema']
            page = schemas[args.schema_offset:args.schema_offset + args.schema_limit]
            page_ids = {item['id'] for item in page}
            items = [item for item in items if item['jenis'] != 'skema' or item['id'] in page_ids]
            following = args.schema_offset + len(page)
            page_metadata = {'schema_count': len(page), 'schema_total': len(schemas),
                'schema_ids': [item['id'] for item in page], 'schema_offset': args.schema_offset,
                'next_schema_offset': following if following < len(schemas) else None}
        teks = kb_context.susun_teks_kb(items)
        if page_metadata:
            teks += (f"\n\nSkema lengkap pada halaman ini: {page_metadata['schema_count']} "
                     f"dari {page_metadata['schema_total']} hasil pencarian. "
                     "Nama fisik dan seluruh kolom skema yang ditampilkan dipertahankan. "
                     "Metadata ini disediakan tool KB; jangan menjalankan query katalog lewat run_sql.")
            if page_metadata['next_schema_offset'] is not None and not terakhir:
                teks += (f" Untuk halaman berikutnya, panggil tool dengan pertanyaan yang sama dan "
                         f"schema_offset={page_metadata['next_schema_offset']}. "
                         "Halaman ini bukan seluruh hasil pencarian.")
        if terakhir:
            teks += "\n\n" + INSTRUKSI_BATAS_KB
        ids = [it["id"] for it in items]
        delivery = None
        if self.runtime_items is not None:
            from app.services.kb_evidence import delivery_evidence
            delivery = delivery_evidence(self.runtime_items, items)

        if self.catatan is not None:
            self.catatan.append({
                "sumber": "tool",
                "pertanyaan": args.pertanyaan,
                "jumlah_item": len(items),
                "ids": ids,
                "panjang_teks": len(teks),
                **({'delivery': delivery} if delivery is not None else {}),
            })

        return ToolResult(
            success=True,
            result_for_llm=teks,
            ui_component=None,
            metadata={"jumlah_item": len(items), "ids": ids,
                      "sumber": "runtime_tenant_kb" if self.runtime_items is not None else "kb_context",
                      **page_metadata},
        )

    def _runtime_retrieve(self, question, *, search_columns=True, khas_ids=None):
        from app.services.vanna_context import retrieve_runtime_items
        return retrieve_runtime_items(self.runtime_items, question, search_columns=search_columns,
                                      khas_ids=khas_ids)


# ---------------------------------------------------------------------------
# 2. Enhancer — pintu deterministik ke system prompt
# ---------------------------------------------------------------------------
class KBInjectorEnhancer(LlmContextEnhancer):
    """Menyuntikkan KB ke system prompt sebelum panggilan LLM pertama.

    Dipanggil oleh `Agent` di `agent.py:604-616` dengan `(system_prompt, message, user)`.
    System prompt hasilnya dipakai ulang di seluruh iterasi tool, sehingga KB tidak
    hilang setelah tool call pertama.
    """

    def __init__(
        self,
        maks_item: int = kb_context.MAKS_ITEM_DEFAULT,
        catatan: Optional[list[dict[str, Any]]] = None,
        aktif: bool = True,
        kecuali_jenis: Optional[set[str]] = None,
        runtime_items: Optional[list[dict]] = None,
    ) -> None:
        self.maks_item = maks_item
        self.catatan = catatan
        self.aktif = aktif
        self.kecuali_jenis = kecuali_jenis
        self.runtime_items = runtime_items

    async def enhance_system_prompt(
        self, system_prompt: str, user_message: str, user: User
    ) -> str:
        if not self.aktif or not (user_message or "").strip():
            return system_prompt

        if self.runtime_items is None:
            items = kb_context.ambil_kb_relevan(
                user_message, maks=self.maks_item, kecuali_jenis=self.kecuali_jenis)
            blok = kb_context.susun_teks_kb(items)
        else:
            # Susunan berawalan stabil: item inti dulu (urutan baku), item khas
            # pertanyaan setelah penanda, agar provider dapat men-cache awalan
            # yang sama antar-pertanyaan. Item yang dikirim tidak berubah.
            from app.services.conversation_intent import PENANDA_KB_DOMAIN, PENANDA_KB_KHAS
            from app.services.vanna_context import item_dasar_ids
            khas: set = set()
            items = KBInjectorTool(runtime_items=self.runtime_items)._runtime_retrieve(
                user_message, search_columns=False, khas_ids=khas)
            indeks = {it["id"]: n for n, it in enumerate(self.runtime_items)}
            # Himpunan dasar (tanpa melihat pertanyaan) di depan agar dapat dibagi
            # lintas domain; tambahan domain dan item khas menyusul.
            blok = kb_context.susun_teks_kb_stabil(
                items, khas, indeks, PENANDA_KB_KHAS,
                dasar_ids=item_dasar_ids(self.runtime_items), penanda_domain=PENANDA_KB_DOMAIN)
        ids = [it["id"] for it in items]
        delivery = None
        if self.runtime_items is not None:
            from app.services.kb_evidence import delivery_evidence
            delivery = delivery_evidence(self.runtime_items, items)

        if self.catatan is not None:
            self.catatan.append({
                "sumber": "enhancer",
                "pertanyaan": user_message,
                "jumlah_item": len(items),
                "ids": ids,
                "panjang_teks": len(blok),
                **({'delivery': delivery} if delivery is not None else {}),
            })

        return f"{system_prompt}\n\n{blok}"

    async def enhance_user_messages(self, messages, user: User):  # type: ignore[override]
        """Sengaja no-op.

        `_build_llm_request` memanggil method ini SETIAP kali request dibangun
        (termasuk setelah setiap tool call). Menambahkan KB di sini akan
        menggandakan konteks berulang kali, jadi KB hanya disuntik lewat
        system prompt.
        """
        return messages


# ---------------------------------------------------------------------------
# 3. Pemasangan resmi ke Agent
# ---------------------------------------------------------------------------
def pasang_kb_injector(
    registry,
    maks_item: int = kb_context.MAKS_ITEM_DEFAULT,
    catatan: Optional[list[dict[str, Any]]] = None,
    access_groups: Optional[list[str]] = None,
    kecuali_jenis: Optional[set[str]] = None,
    runtime_items: Optional[list[dict]] = None,
) -> KBInjectorTool:
    """Daftarkan `KBInjectorTool` ke registry Vanna lewat API resmi."""
    tool = KBInjectorTool(
        maks_item=maks_item, catatan=catatan, kecuali_jenis=kecuali_jenis, runtime_items=runtime_items
    )
    registry.register_local_tool(tool, access_groups or [])
    return tool


def buat_enhancer(
    maks_item: int = kb_context.MAKS_ITEM_DEFAULT,
    catatan: Optional[list[dict[str, Any]]] = None,
    kecuali_jenis: Optional[set[str]] = None,
    runtime_items: Optional[list[dict]] = None,
) -> KBInjectorEnhancer:
    """Buat enhancer untuk diteruskan ke `Agent(llm_context_enhancer=...)`."""
    return KBInjectorEnhancer(
        maks_item=maks_item, catatan=catatan, kecuali_jenis=kecuali_jenis, runtime_items=runtime_items
    )


def ringkas_catatan(catatan: list[dict[str, Any]]) -> dict[str, Any]:
    """Ringkas jejak injeksi (untuk laporan/bukti)."""
    per_sumber: dict[str, int] = {}
    for c in catatan:
        per_sumber[c["sumber"]] = per_sumber.get(c["sumber"], 0) + 1
    return {
        "jumlah_injeksi": len(catatan),
        "per_sumber": per_sumber,
        "detail": catatan,
    }
