# POC Vanna — M7: Eksplorasi API Custom Tool & Hook Injeksi KB

> Status: **hook resmi DITEMUKAN** → M8 dilanjutkan.
> Ruang lingkup: `vanna 2.0.2` (venv terisolasi `backend/.venv-vanna`).
> Tidak ada satu pun file di `vanna/core/...` yang diubah. Semua di bawah ini adalah API publik.

---

## 1. Titik ekstensi resmi yang diumumkan Vanna sendiri

Docstring `Agent` (`vanna/core/agent/agent.py:56-80`) menyebut **7 extensibility points**.
Daftar ini yang jadi dasar eksplorasi, bukan tebakan:

| # | Titik ekstensi | Parameter `Agent(...)` | Dapat melihat pertanyaan user? | Dapat menyentuh prompt LLM? |
|---|---|---|---|---|
| 1 | `lifecycle_hooks` | `lifecycle_hooks=[...]` | ya (`before_message`) | tidak langsung |
| 2 | `llm_middlewares` | `llm_middlewares=[...]` | ya | ya (bisa ubah `LlmRequest`) |
| 3 | `error_recovery_strategy` | `error_recovery_strategy=...` | tidak relevan | tidak |
| 4 | `context_enrichers` | `context_enrichers=[...]` | **tidak** | tidak (hanya `context.metadata`) |
| 5 | **`llm_context_enhancer`** | `llm_context_enhancer=...` | **ya** (arg `user_message`) | **ya** (mengembalikan system prompt baru) |
| 6 | `conversation_filters` | `conversation_filters=[...]` | tidak | memfilter riwayat |
| 7 | `observability_provider` | `observability_provider=...` | ya | tidak (telemetri) |

---

## 2. Kontrak Custom Tool (resmi, dan memang ada)

Kelas abstrak publik: `vanna.core.tool.Tool` (`vanna/core/tool/base.py:16`), diekspor resmi
lewat `vanna/core/tool/__init__.py` (`__all__ = ["Tool", "T", "ToolCall", "ToolContext",
"ToolRejection", "ToolResult", "ToolSchema"]`).

Kontrak yang wajib dipenuhi:

```
class Tool(ABC, Generic[T]):
    @property name -> str
    @property description -> str
    @property access_groups -> List[str]        # opsional, default []
    def get_args_schema() -> Type[T]            # model Pydantic
    async def execute(context: ToolContext, args: T) -> ToolResult
```

Registrasi resmi (bukan monkey-patch): `ToolRegistry.register_local_tool(tool, access_groups)`
(`vanna/core/registry.py:63`). Registry inilah yang diserahkan ke `Agent(tool_registry=...)` —
persis cara `02a`/`02b` memasang `RunSqlTool`.

Referensi implementasi bawaan: `vanna/tools/run_sql.py:18-165` (`RunSqlTool`), memakai
`ToolResult(success=..., result_for_llm=..., ui_component=..., metadata=...)`.

### 2.1 Apakah custom tool bisa menyampaikan KB ke LLM?

**Bisa, tetapi tidak deterministik.** Alurnya di `agent.py:988-1007`:

```python
tool_results.append({
    "tool_call_id": tool_call.id,
    "content": result.result_for_llm if result.success else result.error,
})
...
conversation.add_message(Message(role="tool", content=..., tool_call_id=...))
request = await self._build_llm_request(conversation, tool_schemas, user, system_prompt)
```

Jadi `result_for_llm` dari custom tool **memang masuk ke konteks LLM** sebagai pesan `tool`.
Dua konsekuensi penting dan jujur:

1. **Diskresi LLM.** Tool hanya dipanggil kalau LLM memutuskan memanggilnya. `DefaultSystemPromptBuilder`
   (`vanna/core/system_prompt/default.py:80-124`) hanya menambahkan instruksi "panggil dulu"
   untuk tool bernama `search_saved_correct_tool_uses` — tool buatan kita tidak mendapat
   jaminan itu.
2. **Satu putaran ekstra.** KB baru sampai ke LLM *setelah* satu ronde tool call, bukan
   sebelum SQL pertama ditulis.

---

## 3. Hook resmi untuk injeksi KB yang DETERMINISTIK

### 3.1 `LlmContextEnhancer.enhance_system_prompt` — hook yang dipakai

Deklarasi publik: `vanna/core/enhancer/base.py:54-73`, diekspor resmi di
`vanna/core/enhancer/__init__.py` (`__all__ = ["LlmContextEnhancer", "DefaultLlmContextEnhancer"]`).

```python
async def enhance_system_prompt(
    self, system_prompt: str, user_message: str, user: "User"
) -> str:
    """... This is called once per conversation turn, before any tool calls."""
    return system_prompt
```

**Dipanggil oleh Agent di `agent.py:604-616`** — bukti konkret, bukan asumsi:

```python
system_prompt = await self.system_prompt_builder.build_system_prompt(user, tool_schemas)

# Enhance system prompt with LLM context enhancer
if self.llm_context_enhancer and system_prompt is not None:
    system_prompt = await self.llm_context_enhancer.enhance_system_prompt(
        system_prompt, message, user
    )
```

Tiga sifat yang membuatnya cocok:

- **Deterministik** — dipanggil kode Agent, bukan diputuskan LLM. KB pasti ada di prompt
  sebelum LLM menulis SQL pertama.
- **Punya `user_message`** — bisa melakukan retrieval KB *per pertanyaan*.
- **Bertahan lintas iterasi** — `system_prompt` yang sudah diperkaya dipakai ulang di setiap
  rebuild request di dalam loop tool (`agent.py:1010-1012`), jadi KB tidak hilang setelah
  tool call pertama.

Docstring kelasnya juga menyebut persis use case kita: *"Inject relevant examples or
documentation"* dan contoh `MemoryBasedEnhancer` yang menambahkan hasil pencarian ke
system prompt (`vanna/core/enhancer/base.py:24-51`).

Catatan: `DefaultLlmContextEnhancer` (`vanna/core/enhancer/default.py`) adalah implementasi
bawaan yang menarik 5 `text_memories` dari `AgentMemory`. Ia **tidak** dipakai di POC ini
karena `DemoAgentMemory` kosong; enhancer kita menggantikannya lewat parameter resmi
`llm_context_enhancer=`.

### 3.2 Kenapa BUKAN `ToolContextEnricher` (`context_enrichers`)

`agent.py:544-552` memanggil `enricher.enrich_context(context)` dan hasilnya hanya
`ToolContext` yang diteruskan ke tool. Ia **tidak menyentuh system prompt** maupun pesan LLM.
Docstring-nya sendiri membatasi: *"Enrichers typically modify the context.metadata dict"*
(`vanna/core/enricher/base.py:55-58`). Cocok untuk preferensi user, bukan untuk KB prompt.

### 3.3 Kenapa BUKAN `SystemPromptBuilder` saja

`SystemPromptBuilder.build_system_prompt(self, user, tools)` (`vanna/core/system_prompt/base.py:23-25`)
tidak menerima pesan user — jadi tidak bisa retrieval KB per pertanyaan. Ia juga dipanggil
**sebelum** enhancer (`agent.py:599`), sehingga enhancer tetap merupakan lapisan yang tepat
untuk menambahkan KB dinamis di atas prompt dasar.

---

## 4. Keputusan M8: dua jalur resmi, satu sumber KB

Karena custom tool **ada** dan hook deterministik **ada**, M8 mengimplementasikan keduanya
sekaligus — bukan salah satu:

| Komponen | API resmi | Peran |
|---|---|---|
| `KBInjectorTool` | `Tool` + `register_local_tool` | Sesuai permintaan: **custom tool** yang bisa dipanggil LLM, mengembalikan KB lewat `result_for_llm`. Berguna untuk *refine* / tanya ulang KB saat ragu. |
| `KBInjectorEnhancer` | `LlmContextEnhancer` lewat `llm_context_enhancer=` | Menjamin KB sudah ada di system prompt **sebelum** LLM pertama. Ini yang membuat injeksi tidak bergantung diskresi LLM. |

Keduanya memanggil satu mesin retrieval yang sama: `kb_context.ambil_kb_relevan()` +
`kb_context.susun_teks_kb()` (hasil M6). Satu sumber kebenaran, dua pintu resmi.

---

## 5. Batasan yang dihormati (diverifikasi)

- Tidak ada file di `backend/.venv-vanna/Lib/site-packages/vanna/core/**` yang diedit.
  Seluruh integrasi lewat parameter konstruktor `Agent(...)` dan `register_local_tool(...)`.
- Tidak ada monkey-patching. Subclass hanya dipakai untuk `PostgresRunner` (safety clone)
  dan `ToolRegistry` (perekam SQL), keduanya sudah ada sejak M3-A/M3-B.
- Target DB tetap `poc_vanna_tenant` (guard keras di setiap script).

---

## 6. Kesimpulan M7

> **Hook resmi TERSEDIA dan COCOK. Tidak ada alasan untuk STOP.**
> Lanjut ke M8 dengan strategi dua jalur di §4.
