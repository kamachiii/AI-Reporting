"""M8 - Uji terisolasi KBInjectorTool + KBInjectorEnhancer (TANPA panggilan LLM).

Tujuan pembuktian (3 klaim, masing-masing diuji lewat kode Vanna yang asli):

  K1. Tool benar-benar TERDAFTAR dan skemanya terlihat oleh LLM
      (`ToolRegistry.get_schemas`) - bukan sekadar objek yang dibuat.
  K2. Tool benar-benar BEKERJA saat dipanggil lewat `ToolRegistry.execute`
      dan mengembalikan KB yang relevan.
  K3. KB benar-benar MASUK ke system prompt yang diterima LLM, dijalankan
      melalui `Agent.send_message` sungguhan dengan `LlmService` palsu yang
      merekam setiap `LlmRequest`. Jadi tidak butuh API key dan tidak ada biaya.

Plus pemeriksaan integritas: system prompt TIDAK boleh memuat angka jawaban
ground truth (kalau bocor, pengukuran akurasi jadi tidak sah).

Jalankan (dari root repo):
    backend\\.venv-vanna\\Scripts\\python.exe backend\\poc_vanna\\_uji_kb_injector.py
"""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path

DIR_POC = Path(__file__).resolve().parent
if str(DIR_POC) not in sys.path:
    sys.path.insert(0, str(DIR_POC))

import kb_context  # noqa: E402
import kb_injector_tool as kit  # noqa: E402

from vanna.core.agent.agent import Agent  # noqa: E402
from vanna.core.agent.config import AgentConfig  # noqa: E402
from vanna.core.llm import LlmRequest, LlmResponse  # noqa: E402
from vanna.core.llm.base import LlmService  # noqa: E402
from vanna.core.registry import ToolRegistry  # noqa: E402
from vanna.core.tool import ToolCall, ToolContext  # noqa: E402
from vanna.core.user.models import User  # noqa: E402
from vanna.core.user.request_context import RequestContext  # noqa: E402
from vanna.core.user.resolver import UserResolver  # noqa: E402
from vanna.integrations.local.agent_memory.in_memory import DemoAgentMemory  # noqa: E402

PERTANYAAN_UJI = [
    "berapa total penjualan 2025",
    "berapa jumlah unit terjual tahun 2025",
    "siapa 5 salesman dengan penjualan tertinggi 2025",
    "total omzet servis bengkel tahun 2025",
]

# Angka/jawaban ground truth yang TIDAK BOLEH bocor ke prompt.
TERLARANG_DI_PROMPT = [
    "69.825.000.000", "69825000000", "14.650.498.858", "14650498858",
    "ELYANI BELLA", "NOLA NUR PRATIWI", "350 unit",
]

HASIL: list[tuple[bool, str]] = []


def periksa(ok: bool, pesan: str) -> None:
    HASIL.append((bool(ok), pesan))
    print(f"  [{'LULUS' if ok else 'GAGAL'}] {pesan}")


class LlmPalsu(LlmService):
    """LlmService palsu: merekam semua request, menjawab teks tanpa tool call."""

    def __init__(self) -> None:
        self.requests: list[LlmRequest] = []

    async def send_request(self, request: LlmRequest) -> LlmResponse:
        self.requests.append(request)
        return LlmResponse(content="SELESAI.", tool_calls=None, finish_reason="stop")

    async def stream_request(self, request: LlmRequest):  # pragma: no cover
        self.requests.append(request)
        raise NotImplementedError

    async def validate_tools(self, tools):
        return []


class ResolverSederhana(UserResolver):
    async def resolve_user(self, request_context):
        return User(id="poc-vanna", username="poc-vanna", group_memberships=["user"])


def bangun_agent(llm: LlmPalsu, catatan: list[dict]):
    registry = ToolRegistry()
    kit.pasang_kb_injector(registry, catatan=catatan)
    enhancer = kit.buat_enhancer(catatan=catatan)
    agent = Agent(
        llm_service=llm,
        tool_registry=registry,
        user_resolver=ResolverSederhana(),
        agent_memory=DemoAgentMemory(),
        llm_context_enhancer=enhancer,
        config=AgentConfig(stream_responses=False, max_tool_iterations=6, temperature=0.0),
    )
    return agent, registry, enhancer


async def kumpulkan(agent: Agent) -> list[str]:
    keluar: list[str] = []
    async for komponen in agent.send_message(
        request_context=RequestContext(remote_addr="127.0.0.1", metadata={"poc": "M8"}),
        message=PERTANYAAN_UJI[0],
        conversation_id="uji-m8",
    ):
        sc = getattr(komponen, "simple_component", None)
        if sc is not None and getattr(sc, "text", None):
            keluar.append(str(sc.text))
    return keluar


async def main() -> int:
    print("=" * 78)
    print("M8 - Uji terisolasi KBInjectorTool + KBInjectorEnhancer (tanpa LLM nyata)")
    print("=" * 78)

    # ---------- K1: tool terdaftar & skemanya terlihat LLM -------------------
    print("\nK1. Tool terdaftar di ToolRegistry lewat API resmi")
    llm = LlmPalsu()
    catatan: list[dict] = []
    agent, registry, enhancer = bangun_agent(llm, catatan)
    user = User(id="poc-vanna", username="poc-vanna", group_memberships=["user"])

    schemas = await registry.get_schemas(user)
    nama_tool = [s.name for s in schemas]
    periksa(kit.NAMA_TOOL in nama_tool,
            f"skema tool '{kit.NAMA_TOOL}' terlihat LLM (tools={nama_tool})")

    skema = next((s for s in schemas if s.name == kit.NAMA_TOOL), None)
    periksa(skema is not None and "pertanyaan" in (skema.parameters.get("properties") or {}),
            "skema tool memuat parameter 'pertanyaan' (Pydantic -> JSON Schema otomatis)")
    periksa(isinstance(agent.llm_context_enhancer, kit.KBInjectorEnhancer),
            "enhancer terpasang lewat parameter resmi Agent(llm_context_enhancer=...)")

    # ---------- K2: tool benar-benar bekerja saat dipanggil ------------------
    print("\nK2. Tool bekerja saat dipanggil lewat ToolRegistry.execute")
    ctx = ToolContext(
        user=user, conversation_id="uji-m8", request_id="r1",
        agent_memory=DemoAgentMemory(),
    )
    hasil = await registry.execute(
        ToolCall(id="c1", name=kit.NAMA_TOOL, arguments={"pertanyaan": PERTANYAAN_UJI[0]}),
        ctx,
    )
    periksa(hasil.success, "ToolResult.success = True")
    periksa(kit.JUDUL_BLOK in hasil.result_for_llm, "hasil memuat blok KB (judul blok ditemukan)")
    periksa(hasil.metadata.get("jumlah_item", 0) > 0,
            f"metadata jumlah_item = {hasil.metadata.get('jumlah_item')}")
    periksa("untt_penjualan" in hasil.result_for_llm, "KB memuat tabel untt_penjualan")
    periksa("NOT COALESCE(batal" in hasil.result_for_llm,
            "KB memuat aturan filter batal (integritas transaksi)")

    # ---------- K3: KB masuk ke system prompt via Agent sungguhan -----------
    print("\nK3. KB masuk ke system prompt lewat Agent.send_message")
    await kumpulkan(agent)
    periksa(len(llm.requests) >= 1, f"LLM palsu menerima {len(llm.requests)} request")
    sp = (llm.requests[0].system_prompt or "") if llm.requests else ""
    periksa(kit.JUDUL_BLOK in sp, "system prompt memuat blok KB")

    jejak_enhancer = [c for c in catatan if c["sumber"] == "enhancer"]
    periksa(len(jejak_enhancer) == 1,
            f"enhancer dipanggil tepat 1x per giliran (tercatat {len(jejak_enhancer)}x)")
    if jejak_enhancer:
        periksa(jejak_enhancer[0]["pertanyaan"] == PERTANYAAN_UJI[0],
                "enhancer menerima pertanyaan user (retrieval per-pertanyaan)")
        periksa(jejak_enhancer[0]["jumlah_item"] > 0,
                f"enhancer menyuntik {jejak_enhancer[0]['jumlah_item']} item KB")

    # ---------- Integritas: angka ground truth tidak boleh bocor ------------
    print("\nIntegritas. Angka jawaban ground truth TIDAK bocor ke prompt")
    bocor = [x for x in TERLARANG_DI_PROMPT if x in sp]
    periksa(not bocor, f"tidak ada kebocoran jawaban di system prompt (bocor={bocor})")

    # ---------- Retrieval berbeda per pertanyaan ----------------------------
    print("\nRetrieval. Pilihan KB berbeda sesuai pertanyaan (bukan satu blok statis)")
    llm2 = LlmPalsu()
    catatan2: list[dict] = []
    agent2, _, _ = bangun_agent(llm2, catatan2)
    for i, q in enumerate(PERTANYAAN_UJI, 1):
        async for _ in agent2.send_message(
            request_context=RequestContext(remote_addr="127.0.0.1", metadata={"poc": "M8"}),
            message=q,
            conversation_id=f"uji-m8-q{i}",
        ):
            pass

    kumpulan_ids = []
    for c in catatan2:
        if c["sumber"] == "enhancer":
            kumpulan_ids.append(set(c["ids"]))
            print(f"    - {c['pertanyaan'][:48]:50s} {c['jumlah_item']:2d} item "
                  f"/ {c['panjang_teks']:6d} char")
    periksa(len(kumpulan_ids) == 4, f"4 pertanyaan uji -> 4 injeksi (dapat {len(kumpulan_ids)})")
    if len(kumpulan_ids) == 4:
        periksa(kumpulan_ids[0] != kumpulan_ids[3],
                "KB pertanyaan penjualan BEDA dengan KB pertanyaan servis")
        periksa(len({frozenset(s) for s in kumpulan_ids}) == 4,
                "keempat pertanyaan menghasilkan himpunan KB yang berbeda")
        gabung = set().union(*kumpulan_ids)
        periksa("GL-03" in kumpulan_ids[3] and "AD-servis_bengkel-01" in kumpulan_ids[3],
                "pertanyaan servis menarik aturan servis_bengkel + glosarium omzet servis")
        periksa("GL-05" in kumpulan_ids[2] and "REL-02" in kumpulan_ids[2],
                "pertanyaan salesman menarik glosarium salesman + relasi ke untm_salesman")

    # ---------- Ringkasan ---------------------------------------------------
    gagal = [p for ok, p in HASIL if not ok]
    print("\n" + "=" * 78)
    print(f"RINGKASAN M8: {len(HASIL) - len(gagal)}/{len(HASIL)} pemeriksaan LULUS")
    if gagal:
        print("GAGAL:")
        for p in gagal:
            print(f"  - {p}")
    print(f"korpus KB: {len(kb_context.KB_SEMUA)} item "
          f"(ground truth {len(kb_context.KB_FAKTA_GROUND_TRUTH)} item TIDAK diinjeksi)")
    print("=" * 78)
    return 1 if gagal else 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    raise SystemExit(asyncio.run(main()))
