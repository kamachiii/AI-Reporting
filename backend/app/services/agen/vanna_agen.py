"""Agent Vanna platform: KB, verifier SQL, eksekusi dan pemilihan hasil.

Dipindah dari `poc_vanna/02d_generate_withkb_verifier.py` (fase 2,
docs/RANCANGAN-DATASET-DAN-METRIK.md) tanpa mengubah perilaku. Harness
eksperimen POC (verdict domain, ground truth, `main`) tetap di berkas lama dan
memakai modul ini. Dimuat oleh `vanna_engine._muat_agent_vanna_sdk`.
"""
from __future__ import annotations
from app.services.database_adapters import set_query_timeout; from app.services import kebijakan_tanggal
from app.services.database_source import current_dialect, dialect_instruction, schema_dialect

import asyncio
import hashlib
import json
import os
import re
import time
import uuid
from copy import deepcopy
from types import SimpleNamespace
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

from app.services.agen.jawaban_agen import (
    finalisasi_status_dan_jawaban,
    temperatur_demo,
    bersihkan_hasil_query_vanna,
    jawaban_agregat_scalar,
    jawaban_agregat_satu_baris,
    jawaban_fanout_terverifikasi,
    jawaban_rincian_bulanan,
    pilih_ringkasan_final,
    adalah_teks_hasil_tool,
    kode_error_provider_akses,
    kode_error_provider_transien,
)

BACKEND = Path(__file__).resolve().parents[3]

from app.services.agen import kb_context  # noqa: E402
from app.services.agen import kb_injector_tool as kit  # noqa: E402
from app.services.result_shape_guard import (  # noqa: E402
    append_result_shape_instruction,
    validate_vanna_result_shape,
)


TIMEOUT_DETIK = int(os.getenv("POC_TIMEOUT", "300"))
JEDA_ANTAR_PERTANYAAN = float(os.getenv("POC_JEDA", "5"))
PAKAI_KB = os.getenv("POC_PAKAI_KB", "1") not in {"0", "false", "False", ""}
PAKAI_VERIFIER = os.getenv("POC_VERIFIER", "1") not in {"0", "false", "False", ""}
TANPA_FEWSHOT = os.getenv("POC_KB_TANPA_FEWSHOT", "0") not in {"0", "false", "False", ""}
KECUALI_JENIS = set(kb_context.JENIS_FEWSHOT) if TANPA_FEWSHOT else None
DIR_HASIL = BACKEND / "poc_vanna" / "_artefak"

# Gerbang #6 - parameter produksi (lihat query_verifier + executor F2.4)
# Satu sumber dengan executor platform (`STATEMENT_TIMEOUT` di settings), bukan variabel POC terpisah.
from app.core.config import settings as _settings  # noqa: E402
from app.services.database_adapters import timeout_ms as _timeout_ms  # noqa: E402
from app.services.batas_hasil import MAX_LIMIT
STATEMENT_TIMEOUT_MS = _timeout_ms(_settings.statement_timeout)
OPSI_GATE6 = (
    f"-c statement_timeout={STATEMENT_TIMEOUT_MS} "
    "-c default_transaction_read_only=on"
)

RE_META = re.compile(
    r"\b(information_schema|pg_catalog|pg_class|pg_attribute|pg_namespace|"
    r"pg_tables|pg_views|pg_proc|pg_type|pg_indexes|pg_stat\w*)\b",
    re.I,
)
RE_BATAL = re.compile(r"\bbatal\b", re.I)
RE_RETUR = re.compile(r"\bretur\b", re.I)
RE_READ = re.compile(r"^\s*(select|with|table|show|explain|values)\b", re.I)
RE_VIEW = re.compile(r"^(cari_|api_|vw_|view_)", re.I)

# ---------------------------------------------------------------------------
# Utilitas analisis SQL
# ---------------------------------------------------------------------------
def query_meta(sql: str) -> bool:
    return bool(RE_META.search(sql or ""))


def konfigurasi_llm(ai_config: dict | None) -> dict:
    """Provider/model/base_url untuk agent.

    Platform selalu mengirim `ai_config` hasil resolusi konfigurasi web (user > tenant > global): nilainya dipakai
    apa adanya, tanpa cadangan dari variabel lingkungan atau default tertanam. Konfigurasi tanpa kunci atau model
    adalah galat konfigurasi yang dilaporkan, bukan alasan diam-diam memakai kunci lain (dan bukan `sys.exit`,
    yang di dalam request web mematikan worker). Cadangan `POC_LLM_*` hanya untuk harness POC (`ai_config=None`).
    """
    from app.services.galat_domain import AIConfigError
    if ai_config is not None:
        if not ai_config.get("api_key") or not ai_config.get("model"):
            raise AIConfigError("Konfigurasi AI untuk cabang ini belum lengkap (API key atau model kosong).")
        return {"api_type": ai_config.get("api_type") or "openai", "model": ai_config["model"],
                "api_key": ai_config["api_key"], "base_url": ai_config.get("base_url") or None}
    api_key, model = os.getenv("POC_LLM_API_KEY", ""), os.getenv("POC_LLM_MODEL", "")
    if not api_key or not model:
        raise AIConfigError("Harness POC: set POC_LLM_API_KEY dan POC_LLM_MODEL (lihat poc_vanna/_jalankan_poc.ps1).")
    return {"api_type": "openai", "model": model, "api_key": api_key,
            "base_url": os.getenv("POC_LLM_BASE_URL") or None}


async def panggil_llm_vanna_async_transport(service,request):
    """Cancelable HTTP with the official SDK payload and tool decoder."""
    from openai import AsyncOpenAI
    from vanna.core.llm.models import LlmResponse
    # Provider gateway kadang lambat pada koneksi pertama (connect timeout),
    # dan satu pertanyaan memakai beberapa panggilan berurutan. Batas 60 detik
    # bawaan SDK membuat satu koneksi lambat menggagalkan seluruh jawaban.
    # Timeout per panggilan bisa diatur; kegagalan koneksi dicoba ulang sekali.
    def _angka_lingkungan(nama, bawaan, minimum):
        try:
            nilai = float(os.getenv(nama, bawaan))
        except (TypeError, ValueError):
            return bawaan
        return nilai if nilai >= minimum else bawaan
    batas = _angka_lingkungan('LLM_CALL_TIMEOUT_SECONDS', 90.0, 1.0)
    ulang = int(_angka_lingkungan('LLM_CALL_MAX_RETRIES', 1, 0))
    async with AsyncOpenAI(**{**service._async_client_config,'timeout':batas,'max_retries':ulang}) as client:
        response=await client.chat.completions.create(**service._build_payload(request),stream=False)
    from app.services.ai_usage import normalize_usage, normalize_cached_input
    measured=normalize_usage(getattr(response,'usage',None))
    usage={'prompt_tokens':measured['input'],'completion_tokens':measured['output'],'total_tokens':measured['total']} if measured is not None else None
    cached=normalize_cached_input(getattr(response,'usage',None),measured['input']) if measured else None
    if usage is not None and cached is not None: usage['cached_tokens']=cached
    # Token "berpikir" tersembunyi (mis. DeepSeek/o-series) bila provider
    # melaporkannya; dipakai menjelaskan panggilan lambat dengan output pendek.
    details=getattr(getattr(response,'usage',None),'completion_tokens_details',None)
    reasoning=getattr(details,'reasoning_tokens',None) if details is not None else None
    if usage is not None and type(reasoning) is int and reasoning>=0: usage['reasoning_tokens']=reasoning
    if not response.choices:return LlmResponse(content=None,tool_calls=None,finish_reason=None,usage=usage,metadata={'model':getattr(response,'model',None)})
    choice=response.choices[0]
    return LlmResponse(content=getattr(choice.message,'content',None),
        tool_calls=service._extract_tool_calls_from_message(choice.message) or None,
        finish_reason=getattr(choice,'finish_reason',None),usage=usage,metadata={'model':getattr(response,'model',None)})  # nama model sebenarnya dari provider


def buat_layanan_llm_vanna(*, api_type='openai', **config):
    """Keep Vanna's provider adapter, requiring its native tool contract.

    An initial answer needs evidence or a structured conversation tool.
    After verified data exists the Agent may finish normally, with all tools
    still available for further investigation. Requiring another tool then
    would repeatedly execute already successful SQL.
    """
    if (api_type or 'openai').lower()=='anthropic':
        # Claude lewat SDK resmi Anthropic. Pemaksaan tool ('required') tidak
        # dipakai: model Claude terbaru menolak tool_choice any/tool, jadi
        # tetap 'auto' dan hasil tanpa tool ditangani jalur agent yang sama.
        from app.services.anthropic_llm import buat_layanan_anthropic_vanna
        return buat_layanan_anthropic_vanna(**config)
    from vanna.integrations.openai import OpenAILlmService
    class LayananToolVanna(OpenAILlmService):
        _native_async=True

        async def send_request(self,request):
            return await panggil_llm_vanna_async_transport(self,request)

        def _build_payload(self,request):
            payload=super()._build_payload(request)
            if payload.get('tools'):
                payload['tool_choice']=('auto' if (getattr(request,'metadata',None) or {}).get('verified_result_available') else 'required')
            # The installed SDK omits LlmRequest.temperature from its payload.
            # Forward the Agent's configured value rather than provider default.
            payload['temperature']=request.temperature
            return payload
    service=LayananToolVanna(**config)
    service._async_client_config={k:v for k,v in config.items() if k!='model'}
    return service


def hasil_final_tersedia(rekam,eksekusi):
    """Only the latest accepted, executed data query permits a final answer."""
    if any(item.get('result_id') for item in eksekusi):
        from app.services.agent_results import select_current_result
        return select_current_result(rekam,eksekusi) is not None
    if not rekam or not eksekusi:
        return False
    last=rekam[-1]
    result=eksekusi[-1]
    return (last.get('ok') is True and last.get('executed_sql')==result.get('sql')
            and not last.get('meta') and not result.get('meta')
            and result.get('sql') in {last.get('sql'),last.get('sql_final_verifier'),last.get('limit_dipaksa')})


def catat_hasil_sql(rekam,eksekusi,result):
    result['result_id']='r_'+uuid.uuid4().hex
    eksekusi.append(result)
    if rekam:
        last=rekam[-1]
        if last.get('ok') is True and result.get('sql') in {last.get('sql'),last.get('sql_final_verifier'),last.get('limit_dipaksa')}:
            last['executed_sql']=result['sql']
            for field in ('attempt_id','result_role','request_context','tool'):
                if field in last:result[field]=deepcopy(last[field])


def catat_ringkasan_hasil_final(timing,response,rekam,eksekusi,ada_hasil_tool):
    """Bind a terminal provider answer to the current executed data result."""
    timing.pop('_final_result_summary',None)
    content=getattr(response,'content',None)
    if (not ada_hasil_tool or not hasil_final_tersedia(rekam,eksekusi)
        or getattr(response,'tool_calls',None) or getattr(response,'finish_reason',None)=='length'
        or not isinstance(content,str) or not content.strip() or adalah_teks_hasil_tool(content)):
        return
    from app.services.agent_results import select_current_result
    selected=select_current_result(rekam,eksekusi) if any(e.get('result_id') for e in eksekusi) else eksekusi[-1]
    timing['_final_result_summary']={'sql':selected['sql'],'result_id':selected.get('result_id'),'text':content,
        'attempt_count':len(rekam),'execution_count':len(eksekusi)}


def ringkasan_hasil_final(timing,rekam,eksekusi):
    candidate=timing.pop('_final_result_summary',None)
    from app.services.agent_results import select_current_result
    selected=select_current_result(rekam,eksekusi) if any(e.get('result_id') for e in eksekusi) else eksekusi[-1] if eksekusi else None
    if (candidate and hasil_final_tersedia(rekam,eksekusi)
        and selected and candidate['sql']==selected['sql'] and candidate.get('result_id')==selected.get('result_id')
        and candidate['attempt_count']==len(rekam)
        and candidate['execution_count']==len(eksekusi)):
        return candidate['text']
    return None


def jalan_pintas_ditahan(timing,eksekusi,intent_question,answer_checks_enabled) -> bool:
    """True bila jawaban deterministik tidak boleh menutup giliran; model harus dipanggil lagi.

    - ada tool call yang ditolak sejak panggilan model terakhir (model belum melihat penolakannya);
    - perbandingan tahun yang diminta belum tercakup hasil yang sudah dijalankan (model masih bisa melengkapi;
      tanpa ini galat cakupan baru muncul di akhir sebagai kegagalan jawaban).
    """
    if timing.get('_penolakan_tertunda'):
        return True
    if answer_checks_enabled and intent_question and eksekusi:
        from app.services.result_shape_guard import comparison_coverage_error
        if comparison_coverage_error(intent_question,[e.get('sql') or '' for e in eksekusi]):
            return True
    return False


def has_current_tool_result(messages):
    """Historic tool results are not work performed for the new question."""
    start=max((i for i,message in enumerate(messages) if getattr(message,'role',None)=='user'),default=-1)
    return any(getattr(message,'role',None)=='tool' for message in messages[start+1:])


def koreksi_argumen_tool_vanna(name,error,previous_result):
    """Repair native tool argument errors without filling the AI's answer."""
    validation=str(error or '')
    details=re.findall(r'^([A-Za-z_]\w*(?:\.(?:[A-Za-z_]\w*|\d+))*)\s*\n\s*[^\n]*\[type=([a-z_]+),',validation,re.M)
    schema_feedback = ''
    if validation.startswith('Invalid arguments') and details:
        extra=[path for path,kind in details if kind=='extra_forbidden']
        invalid=[path+' ('+kind+')' for path,kind in details if kind!='extra_forbidden']
        guidance=[]
        if extra:guidance.append('Hapus field yang tidak dikenali schema tool: '+', '.join(extra)+'.')
        if name=='run_sql' and 'request_interpretation.result_role' in extra:
            guidance.append('result_role harus sejajar dengan sql di tingkat teratas, bukan di dalam request_interpretation.')
        if invalid:guidance.append('Perbaiki tipe/nilai field sesuai schema tool: '+', '.join(invalid)+'.')
        schema_feedback = ' '.join(guidance)+' '
        if name not in {'explain_previous_result','diagnose_previous_result'} or not previous_result:
            return schema_feedback+('Kirim ulang argumen lengkap. Jangan mengubah SQL atau makna permintaan hanya untuk memperbaiki format metadata.' if name=='run_sql' else 'Kirim ulang argumen lengkap sesuai schema tool.')
    if not str(error or '').startswith('Invalid arguments:'):
        return error
    if name=='run_sql':
        return ('Kirim objek JSON lengkap dengan sql berupa query native sumber aktif yang baca-saja. Jangan kirim {}. '
                'request_interpretation opsional berisi field yang dikenali schema tool; SQL tetap ditulis oleh AI.')
    if name=='kb_domain_rules':
        return ('Kirim objek JSON dengan field wajib pertanyaan berisi pertanyaan atau kebutuhan '
                'informasi yang sedang diperiksa. Jangan kirim {}. Tool ini mencari definisi, '
                'skema dan relasi cabang aktif; bukan menjalankan SQL.')
    if name=='respond_to_conversation':
        # Sebutkan aturan yang dilanggar. Pesan umum saja membuat model
        # mengulang kesalahan yang sama (audit 15114-15117: 8 penolakan).
        from app.services.tool_arguments import validation_summary
        aturan={
            'answer_only_for_data_answer':'Field answer hanya untuk kind data_answer; untuk kind lain hapus answer (teks balasan disusun aplikasi).',
            'data_answer_requires_result_id':'Kind data_answer wajib result_id dari hasil run_sql; kind lain tidak boleh mengirim result_id.',
            'supporting_only_for_data_answer':'supporting_answers hanya untuk kind data_answer; hapus field itu.',
            'clarification_fields_only_for_clarification':'clarification_question dan missing_information hanya untuk kind clarification; hapus untuk kind lain.',
            'interpretation_only_for_clarification':'request_interpretation hanya untuk kind clarification; hapus untuk kind lain.',
            'clarification_requires_missing_information':'Kind clarification wajib mengisi clarification_question dan missing_information bersamaan.',
            'refusal_requires_reason':'Kind refusal wajib refusal_reason (credentials, write_operation, atau outside_permissions); kind lain tidak boleh mengisinya.',
        }
        spesifik=[aturan[r] for r in validation_summary(error,None).get('rules',[]) if r in aturan]
        return ' '.join(spesifik+['Kirim ulang argumen sesuai kind. Untuk data_answer cukup kind, result_id, dan answer opsional; '
                'request_interpretation hanya untuk clarification. Jangan menyalin konteks ke pemilihan hasil.'])
    if not previous_result:
        return error
    tabs={t['id']:t['title'] for t in previous_result['tabs']}
    if name=='explain_previous_result':
        return (schema_feedback+'Kirim objek JSON lengkap dengan dua field wajib: tab_ids (daftar ID tab dari '
                +json.dumps(tabs,ensure_ascii=False)+') dan explanation (teks penjelasan 1-2400 karakter). '
                'Jangan kirim {}. Pilih semua tab yang buktinya disebut, termasuk angka bulan atau total '
                'dari tab pembanding. Isi explanation berdasarkan bukti hasil sebelumnya, bukan penyebab bisnis yang belum terbukti.')
    if name=='diagnose_previous_result':
        return (schema_feedback+'Kirim objek JSON lengkap dengan tab_id dari '+json.dumps(tabs,ensure_ascii=False)
                +' dan sql (query diagnosis dalam cakupan tab itu). Jangan kirim {}.')
    return error


def koreksi_verifier_untuk_agent(verdict):
    """Actionable preflight feedback; AI still writes and verifies the next SQL."""
    gate=verdict.get('gate');reason=str(verdict.get('reason') or '')
    text=f'[{gate}] {reason}'
    if gate=='explain' and re.match(r'estimasi (?:cost|baris) \d+(?:[.,]\d+)? melebihi budget ',reason):
        text+=(' Rencana database berhasil dibuat, tetapi melampaui budget. '
               'Mengirim SQL yang sama kembali tidak memperbaiki estimasinya. '
               'Perbaiki struktur sambil menjaga domain, periode, metrik, NULL dan populasi yang diminta. '
               'Jika rincian diagregasi sebelum JOIN ke induk yang sudah difilter, batasi rincian '
               'melalui kunci induk yang masuk scope sebelum agregasi (misalnya semi-join/EXISTS/IN). '
               'Jangan menggandakan rincian melalui induk yang kuncinya tidak unik. '
               'Induk tanpa rincian tetap dipertahankan bila diminta. Jangan menghapus tahun, '
               'rincian, atau mengganti ukuran hanya untuk menurunkan cost. '
               'Jika arti nilai tidak tersedia belum dipilih, itu perlu klarifikasi sebelum SQL, '
               'bukan asumsi COALESCE; penolakan teknis yang sudah terjadi tetap kegagalan teknis.')
    return text


def ringkas_hasil_tool_sql(teks: str) -> str:
    """Hapus instruksi file/visualisasi yang tool chat ini tidak sediakan."""
    hasil = re.sub(
        r"\n?\(Results truncated to 1000 characters\..*?VISUALIZE_DATA CALL\)",
        "\n[Pratinjau hasil dipotong setelah 1000 karakter.]",
        teks or "", flags=re.I | re.S,
    )
    baris = hasil.splitlines()
    for indeks, isi in enumerate(baris):
        if isi.startswith("Results saved to file:"):
            baris = baris[:indeks]
            break
    return "\n".join(baris).strip()


class _FilesystemHasilSqlSementara:
    """RunSqlTool meminta FileSystem untuk menulis CSV, tetapi chat tidak memakainya."""

    async def write_file(self, filename: str, content: str, context,
                         overwrite: bool = False) -> None:
        # Hasil query sudah ditangkap RunnerPoolAman untuk response/audit.
        # Tidak ada visualize_data/read-file tool pada registry chat ini.
        return None


def tabel_dari_sql(sql: str) -> list[str]:
    """Daftar tabel yang direferensikan SQL (sqlglot, dialect postgres)."""
    if not sql:
        return []
    try:
        import sqlglot
        from sqlglot import exp
    except Exception:
        return []
    try:
        tree = sqlglot.parse_one(sql, read=current_dialect())
    except Exception:
        return []
    cte = {c.alias_or_name.lower() for c in tree.find_all(exp.CTE)}
    out: set[str] = set()
    for tb in tree.find_all(exp.Table):
        nama = (tb.name or "").lower()
        if not nama or nama in cte:
            continue
        skema = (tb.db or "").lower()
        out.add(f"{skema}.{nama}" if skema else nama)
    return sorted(out)


def _pohon_kanonik(sql: str):
    """Pohon analisis kanonik (Fase 1.3) atau None bila tidak terurai."""
    from app.services.sql_analysis import parse_analysis
    try:
        return parse_analysis(sql, read=current_dialect())
    except Exception:
        return None


def _grain_sql(sql: str) -> set[str]:
    from app.services.kalender_ast import grain_ekspresi
    pohon = _pohon_kanonik(sql)
    return grain_ekspresi(pohon) if pohon is not None else set()


def validasi_kontrak_sql(sql: str, contract: str) -> dict:
    """Pastikan SQL fanout sesuai maksud servis 20K sebelum EXPLAIN/eksekusi."""
    if contract.startswith("annual_") and "_monthly_" in contract:
        nama_kontrak, tahun = contract.rsplit("_", 1)
        spesifikasi = {
            "annual_sales_monthly": (
                {"untt_penjualan"}, {"bulan", "unit_terjual", "total_omzet"}, 1,
            ),
            "annual_service_monthly": (
                {"srvt_wo", "srvt_faktur"},
                {"bulan", "jumlah_kunjungan_wo", "jumlah_faktur_servis",
                 "omzet_faktur_servis"}, 2,
            ),
            "annual_service_20k_monthly": (
                {"srvt_wo", "srvt_wodetail"}, {"bulan", "kunjungan_20k"}, 1,
            ),
            "annual_parts_monthly": (
                {"srvt_wo", "srvt_wodetail"},
                {"bulan", "jumlah_baris_part", "total_nilai_part"}, 1,
            ),
        }
        if nama_kontrak not in spesifikasi or not re.fullmatch(r"20\d{2}", tahun):
            return {"ok": False, "reason": "kontrak analitik bulanan tidak dikenal"}
        tabel_wajib, kolom_wajib, jumlah_group = spesifikasi[nama_kontrak]
        sql_lower = (sql or "").lower()
        tables = {nama.rsplit(".", 1)[-1] for nama in tabel_dari_sql(sql)}
        if not tabel_wajib.issubset(tables):
            return {"ok": False, "reason": "SQL analitik bulanan memakai sumber data yang keliru"}
        if "month" not in _grain_sql(sql) and not re.search(
                r"\bextract\s*\(\s*month\s+from\b|\bdate_trunc\s*\(\s*'month'", sql_lower):
            return {"ok": False, "reason": "SQL analitik harus membentuk kolom bulan dari tanggal"}
        if len(re.findall(r"\bgroup\s+by\b", sql_lower)) < jumlah_group:
            return {"ok": False, "reason": "SQL analitik harus mengelompokkan setiap sumber per bulan"}
        if not re.search(rf"\b{tahun}\b", sql_lower):
            return {"ok": False, "reason": f"SQL analitik harus memfilter tahun {tahun}"}
        try:
            import sqlglot
            tree = sqlglot.parse_one(sql, read=current_dialect())
            aliases = {str(expr.alias_or_name).lower() for expr in tree.expressions}
        except Exception:
            return {"ok": False, "reason": "SQL analitik bulanan tidak memiliki SELECT yang valid"}
        from app.services.result_shape_guard import canonical_month_column
        aliases = {canonical_month_column(alias) for alias in aliases}
        if not kolom_wajib.issubset(aliases):
            return {"ok": False, "reason": "Kolom laporan yang belum tersedia: " +
                    ", ".join(sorted(kolom_wajib - aliases))}
        if nama_kontrak == "annual_service_monthly":
            cte_jumlah = {cte.alias_or_name.lower() for cte in tree.find_all(sqlglot.exp.CTE)}
            if (not {"kunjungan_bulanan", "faktur_bulanan"}.issubset(cte_jumlah)
                    or not re.search(r"\bfull\s+outer\s+join\b", sql_lower)):
                return {"ok": False, "reason": "WO dan faktur harus diagregasi per bulan sebelum digabung"}
        if nama_kontrak == "annual_service_20k_monthly":
            col_tanggal = r"(?:[a-z_]\w*\s*\.\s*)?tanggal"
            predikat = [
                bagian.sql(dialect=current_dialect()).lower()
                for bagian in _pecah_predikat_and(tree.args.get("where"))
            ]
            awal = any(re.search(
                rf"\b{col_tanggal}\s*>=\s*(?:date\s*)?'?{tahun}-01-01'?\b",
                bagian,
            ) for bagian in predikat)
            akhir = any(re.search(
                rf"\b{col_tanggal}\s*<\s*(?:date\s*)?'?{int(tahun) + 1}-01-01'?\b",
                bagian,
            ) for bagian in predikat)
            tahun_via_extract = any(re.search(
                rf"\bextract\s*\(\s*year\s+from\s+{col_tanggal}\s*\)\s*(?:::int\s*)?=\s*{tahun}\b",
                bagian,
            ) for bagian in predikat)
            # Kalender kanonik (Fase 1.3): batas dan tahun dibaca dari AST di semua dialek
            # (toDate() ClickHouse, YEAR()/DATEPART SQL Server), regex di atas sebagai cadangan.
            from app.services.kalender_ast import batas_tanggal, bentuk_kalender_kolom, sama_dengan_tahun
            bagian_ast = list(_pecah_predikat_and(tree.args.get("where")))
            batas = [batas_tanggal(b) for b in bagian_ast]
            awal = awal or any(b and b[0] == "gte" and b[2] == "tanggal" and b[3] == f"{tahun}-01-01"
                               for b in batas)
            akhir = akhir or any(b and b[0] == "lt" and b[2] == "tanggal" and b[3] == f"{int(tahun) + 1}-01-01"
                                 for b in batas)
            tahun_via_extract = tahun_via_extract or any(
                sama_dengan_tahun(b, tahun) and any((c.name or "").lower() == "tanggal"
                                                    for c in b.find_all(sqlglot.exp.Column))
                for b in bagian_ast)
            if not ((awal and akhir) or tahun_via_extract):
                return {"ok": False, "reason": f"servis 20K harus dibatasi tepat ke tahun {tahun}"}
            pohon = _pohon_kanonik(sql)
            bulan_dari_tanggal = pohon is not None and any(
                jenis == "ekstrak" and unit == "month" and kolom == "tanggal"
                for jenis, unit, _alias, kolom in bentuk_kalender_kolom(pohon))
            if not bulan_dari_tanggal and not re.search(
                rf"\bextract\s*\(\s*month\s+from\s+{col_tanggal}\s*\)",
                sql_lower,
            ):
                return {"ok": False, "reason": "servis 20K bulanan harus mengelompokkan tanggal WO per bulan"}
            validasi_20k = validasi_kontrak_sql(sql, "service_20k")
            if not validasi_20k["ok"]:
                return validasi_20k
        return {"ok": True, "reason": None}

    if contract in {"service_20k_monthly", "sales_monthly"}:
        try:
            import sqlglot
            from sqlglot import exp
            tree = sqlglot.parse_one(sql, read=current_dialect())
            aliases = {str(expr.alias_or_name).lower(): expr for expr in tree.expressions}
        except Exception:
            return {"ok": False, "reason": "SQL analitik bulanan tidak memiliki SELECT yang valid"}

        sql_lower = (sql or "").lower()
        tabel_wajib, kolom_wajib, kolom_tanggal = (
            ({"srvt_wo", "srvt_wodetail"}, {"periode_bulan", "kunjungan_20k"}, "w.tanggal")
            if contract == "service_20k_monthly"
            else ({"untt_penjualan"},
                  {"periode_bulan", "unit_terjual", "total_omzet"}, "p.tanggal")
        )
        tables = {nama.rsplit(".", 1)[-1] for nama in tabel_dari_sql(sql)}
        if not tabel_wajib.issubset(tables):
            return {"ok": False, "reason": "SQL analitik bulanan memakai sumber data yang keliru"}
        from app.services.result_shape_guard import canonical_month_column
        period = next((expr for name, expr in aliases.items()
                       if canonical_month_column(name) == "bulan"), None)
        if period is not None:
            aliases.setdefault("periode_bulan", period)
        if not kolom_wajib.issubset(aliases):
            return {"ok": False, "reason": "Kolom laporan yang belum tersedia: " +
                    ", ".join(sorted(kolom_wajib - aliases.keys()))}
        pola_periode = (
            rf"\bdate_trunc\s*\(\s*'month'\s*,\s*{re.escape(kolom_tanggal)}\s*\)"
        )
        from app.services.kalender_ast import bentuk_kalender_kolom
        alias_tanggal, nama_tanggal = kolom_tanggal.split(".")
        periode_ast = ("potong", "month", alias_tanggal, nama_tanggal) in bentuk_kalender_kolom(
            aliases["periode_bulan"])
        if not periode_ast and not re.search(
            pola_periode,
            aliases["periode_bulan"].sql(dialect=current_dialect()).lower(),
        ):
            return {"ok": False, "reason": "SQL analitik harus membentuk bulan dari tanggal sumber yang benar"}
        if not re.search(r"\bgroup\s+by\b", sql_lower):
            return {"ok": False, "reason": "SQL analitik harus mengelompokkan hasil per bulan"}

        if contract == "service_20k_monthly":
            validasi_20k = validasi_kontrak_sql(sql, "service_20k")
            if not validasi_20k["ok"]:
                return validasi_20k
        else:
            if not isinstance(aliases["unit_terjual"].this, exp.Count):
                return {"ok": False, "reason": "unit_terjual harus dihitung dari jumlah transaksi"}
            if not isinstance(aliases["total_omzet"].this, exp.Sum):
                return {"ok": False, "reason": "total_omzet harus dijumlahkan per bulan"}
        return {"ok": True, "reason": None}

    if contract != "service_20k":
        return {"ok": False, "reason": "kontrak SQL tidak dikenal"}

    sql_lower = (sql or "").lower()
    tables = {nama.rsplit(".", 1)[-1] for nama in tabel_dari_sql(sql)}
    if not {"srvt_wo", "srvt_wodetail"}.issubset(tables):
        return {"ok": False, "reason": "SQL servis 20K harus memakai srvt_wo dan srvt_wodetail"}

    distinct_wo = re.search(
        r"\bcount\s*\(\s*distinct\s+(?:[a-z_]\w*\s*\.\s*)?\"?nomor\"?\s*\)",
        sql_lower,
    )
    if not distinct_wo:
        return {"ok": False, "reason": "servis 20K harus menghitung nomor WO secara distinct"}

    positive_patterns = re.findall(r"\bilike\s+'([^']*)'", sql_lower)
    if not any(re.search(r"(?<!\d)(?:20\.000|20000|20k)", pattern)
               for pattern in positive_patterns):
        return {"ok": False, "reason": "filter tasklist harus mencocokkan servis 20.000 KM"}

    excluded_patterns = set(re.findall(
        r"\bnot\s+ilike\s+'([^']*)'", sql_lower))
    required_exclusions = {"%120k%", "%220k%", "%120.000%", "%220.000%"}
    if not required_exclusions.issubset(excluded_patterns):
        return {"ok": False, "reason": "filter servis 20K harus mengecualikan paket 120K dan 220K"}

    return {"ok": True, "reason": None}


def _pecah_predikat_and(node) -> list:
    """Kembalikan konjungsi teratas WHERE agar filter tahun tidak lolos via OR."""
    if node is None:
        return []
    try:
        from sqlglot import exp
    except Exception:
        return [node]
    if isinstance(node, exp.Where):
        node = node.this
    if isinstance(node, exp.And):
        return _pecah_predikat_and(node.this) + _pecah_predikat_and(node.expression)
    return [node]


def pilih_sql_final_dieksekusi(eksekusi: list[dict],rekam=None) -> str | None:
    """SQL data terakhir yang BENAR-BENAR dieksekusi (bukan query meta)."""
    if rekam is not None and any(e.get('result_id') for e in eksekusi):
        from app.services.agent_results import select_current_result
        selected=select_current_result(rekam,eksekusi)
        return selected['sql'] if selected else None
    data = [e["sql"] for e in eksekusi if not query_meta(e["sql"])]
    if data:
        return data[-1]
    return eksekusi[-1]["sql"] if eksekusi else None


def _json_aman(x):
    from app.services.result_numbers import json_number
    if isinstance(x, (Decimal, int, float)):
        return json_number(x)
    if isinstance(x, (date, datetime)):
        return x.isoformat()
    return x


def dataframe_records_json(df):
    """Keep SQL NULL distinct from zero and serialize special numbers safely."""
    return [{key:_json_aman(value) for key,value in row.items()}
            for row in df.to_dict("records")]


# ---------------------------------------------------------------------------
# Verifier (gerbang #1-#5) - dipanggil SEBELUM eksekusi
# ---------------------------------------------------------------------------
from app.services.conversation_intent import PENANDA_KONTEKS_DINAMIS  # noqa: E402

ROLE_SCOPE_SYSTEM_INSTRUCTION = """
Batas izin role data (instruksi server, wajib ditaati):
- Skema yang diberikan Agent adalah satu-satunya skema yang boleh dipakai. Jangan
  menyimpulkan, menebak, atau meminta data di luar skema efektif tersebut.
- Jika permintaan memuat beberapa bagian yang jelas terpisah, jawab bagian yang
  dapat dihitung sepenuhnya dari skema efektif. Jangan menyertakan bagian yang
  tidak dapat diakses, jangan mengganti metrik/sumbernya, dan jelaskan bahwa
  bagian itu tidak disertakan karena batas hak akses role.
- Jika tidak ada bagian yang bisa dijawab dalam scope, gunakan tool percakapan
  dengan kind refusal dan refusal_reason outside_permissions. Jangan mengubah
  penolakan scope menjadi error teknis atau jawaban angka tanpa bukti.
- Penolakan verifier atas scope adalah final untuk objek tersebut. Jangan
  mengulang SQL yang sama atau mencoba jalur, tabel, kolom, atau tool lain untuk
  memperoleh data yang dilarang.
""".strip()


def periksa_makna_sql(sql: str, question: str | None, request_spec: dict | None, schema_config: dict, *,
                      kebijakan_status: dict | None = None, sql_contract: str | None = None, kebijakan_tgl: dict | None = None,
                      allow_implicit_report_monthly: bool = True,
                      diagnostic_tab: dict | None = None) -> dict | None:
    """Gerbang makna verifier (bukan keamanan): penolakan pertama, atau None bila lolos.

    Fungsi murni tanpa database, dipakai `PenghubungVerifier` dan alat korpus gerbang
    (`scripts/korpus_gerbang.py`) supaya putar ulang offline sama dengan produksi.
    """
    if query_meta(sql):
        return None
    if question:
        spec=dict(request_spec or {})
        if diagnostic_tab:
            spec.update(purpose='diagnostic',resolved_question=diagnostic_tab['scope'])
        ranking=spec.get('ranking') or {}
        if ranking.get('count') and len((request_spec or {}).get('periods',[]))>1 and not ranking.get('cohort'):
            return {'ok':False,'gate':'ambiguity','reason':'Periode perbandingan sudah diketahui. Minta klarifikasi spesifik: ranking tipe yang sama dari gabungan periode, atau ranking terpisah setiap periode? Jangan mengubah domain/tahun yang sudah diminta.','detail':{}}
        from app.services.result_shape_guard import transaction_status_error;from app.services.gerbang_flag import flag_dikelompokkan_error
        status_error=transaction_status_error(sql,question,schema_config,policy=kebijakan_status) or flag_dikelompokkan_error(sql,question)
        if status_error:
            return {'ok':False,'gate':'intent','reason':status_error,'detail':{}}
        # Reuse the same annual/monthly + explicit-dimension contract, including year-scope checks.
        with kebijakan_tanggal.cakupan(kebijakan_tgl): alasan_bentuk = validate_vanna_result_shape(
            sql, question, request_spec=spec, allow_implicit_report_monthly=allow_implicit_report_monthly)
        if alasan_bentuk:
            return {"ok": False, "gate": "intent", "reason": alasan_bentuk, "detail": {}}
    if sql_contract:
        kontrak = validasi_kontrak_sql(sql, sql_contract)
        if not kontrak["ok"]:
            return {"ok": False, "gate": "intent", "reason": kontrak["reason"], "detail": {}}
    return None


def _kebijakan_status_katalog(katalog_runtime: dict | None) -> dict | None:
    """Review 4.2: flag transaksi tidak valid dari katalog; None (kamus cadangan) bila katalog tidak dimuat."""
    if not katalog_runtime:
        return None
    from app.services.katalog_runtime import kebijakan_status_transaksi
    from app.services.result_shape_guard import KEBIJAKAN_STATUS_CADANGAN
    return kebijakan_status_transaksi(katalog_runtime, KEBIJAKAN_STATUS_CADANGAN)


class PenghubungVerifier:
    """Jembatan ke `query_verifier.verify_query` (gerbang #1-#5) untuk clone.

    Satu koneksi asyncpg dipakai ulang untuk semua EXPLAIN pre-flight; koneksi
    ini hanya dipakai verifier (tidak mengeksekusi query data). Gerbang #6 ada
    di runner eksekusi.
    """

    def __init__(self, cfg_db: dict, schema_config: dict, kb_forbidden=None,
                 tenant_pool=None, sql_contract: str | None = None,
                 result_shape_question: str | None = None,
                 allow_implicit_report_monthly: bool = True,
                 request_spec: dict | None = None,
                 answer_checks_enabled: bool = True,
                 role_scope_schema: dict | None = None,
                 kebijakan_status: dict | None = None, kebijakan_tgl: dict | None = None) -> None:
        self.cfg_db = cfg_db
        self.schema_config = schema_config
        self.kb_forbidden = kb_forbidden
        self.tenant_pool = tenant_pool
        self.sql_contract = sql_contract
        self.result_shape_question = result_shape_question
        self.allow_implicit_report_monthly = allow_implicit_report_monthly
        self.request_spec=request_spec
        self.answer_checks_enabled = answer_checks_enabled
        self.role_scope_schema = role_scope_schema
        self.kebijakan_status, self.kebijakan_tgl = kebijakan_status, kebijakan_tgl  # None = kamus cadangan gerbang
        self._conn = None
        self._conn_dari_pool = False
        self.dipanggil = 0
        self.gagal_bridge = 0

    def ditolak_oleh_scope_role(self, sql: str, verdict: dict) -> bool:
        if (self.role_scope_schema is None
                or verdict.get("gate") != "whitelist"):
            return False
        from app.services.role_guard import sql_ditolak_hanya_oleh_scope_role
        return sql_ditolak_hanya_oleh_scope_role(
            sql, self.schema_config, self.role_scope_schema,
            kb_forbidden=self.kb_forbidden)

    async def _conn_baru(self):
        import asyncpg

        return await asyncpg.connect(
            host=self.cfg_db["host"],
            port=self.cfg_db["port"],
            database=self.cfg_db["database"],
            user=self.cfg_db["user"],
            password=self.cfg_db["password"],
            timeout=10,
            server_settings={
                "default_transaction_read_only": "on",
                "statement_timeout": str(STATEMENT_TIMEOUT_MS),
            },
        )

    async def _factory(self):
        if self.tenant_pool is not None:
            if self._conn is None:
                self._conn = await self.tenant_pool.acquire()
                self._conn_dari_pool = True
                await set_query_timeout(self._conn, STATEMENT_TIMEOUT_MS, local=False)
            return self._conn
        if self._conn is None or self._conn.is_closed():
            self._conn = await self._conn_baru()
        return self._conn

    async def verifikasi(self, sql: str, max_rows: int = MAX_LIMIT, *, diagnostic_tab: dict | None = None) -> dict:
        from app.services.query_verifier import verify_query

        self.dipanggil += 1
        if self.answer_checks_enabled:
            tolak = periksa_makna_sql(
                sql, self.result_shape_question, self.request_spec, self.schema_config,
                kebijakan_status=self.kebijakan_status, sql_contract=self.sql_contract, kebijakan_tgl=self.kebijakan_tgl,
                allow_implicit_report_monthly=self.allow_implicit_report_monthly, diagnostic_tab=diagnostic_tab)
            if tolak:
                return tolak
        try:
            return await verify_query(
                sql, self.schema_config, self._factory,
                kb_forbidden=self.kb_forbidden, max_rows=max_rows
            )
        except Exception as e:  # fail-closed: verifier yang error = TOLAK
            self.gagal_bridge += 1
            return {
                "ok": False,
                "gate": "infra",
                "reason": f"verifier gagal dijalankan: {type(e).__name__}: {str(e)[:200]}",
                "detail": {},
            }
        finally:
            # In the application, return the preflight connection immediately.
            # The Vanna SQL runner acquires its own tenant-pool connection after
            # verification, so holding this one for the full Agent lifetime
            # needlessly doubles peak connections per fanout tab.
            if self.tenant_pool is not None and self._conn is not None:
                try:
                    await self.tenant_pool.release(self._conn)
                finally:
                    self._conn = None
                    self._conn_dari_pool = False

    async def tutup(self) -> None:
        if self._conn is not None:
            if self._conn_dari_pool:
                await self.tenant_pool.release(self._conn)
            elif not self._conn.is_closed():
                await self._conn.close()
            self._conn = None
            self._conn_dari_pool = False


# ---------------------------------------------------------------------------
# Agent
# ---------------------------------------------------------------------------
async def panggil_llm_vanna_nonblocking(layanan, request):
    """Jalankan adapter OpenAI Vanna yang memakai client sinkron di worker thread.

    OpenAILlmService.send_request adalah coroutine, tetapi implementasinya
    memanggil `chat.completions.create` sinkron. Tanpa pemindahan ini, satu
    respons provider menahan event loop dan membuat tab fanout lain ikut antre.
    """
    if getattr(layanan,'_native_async',False):return await layanan.send_request(request)
    return await asyncio.to_thread(
        asyncio.run, layanan.send_request(request))


# Callback progres opsional (diisi engine untuk jalur stream pertanyaan
# tunggal). ContextVar dipakai agar tidak perlu dioper lewat setiap lapisan
# Agent Vanna. Pesan bersifat umum: tanpa SQL, nama tabel, atau angka.
import contextvars  # noqa: E402
PROGRES_AGENT: contextvars.ContextVar = contextvars.ContextVar('progres_agent', default=None)


NARRATIVE_BREVITY_INSTRUCTION = """
PANJANG RINGKASAN:
- Hasil query sudah tampil lengkap sebagai tabel/grafik di bawah jawaban, jadi jangan membacakan ulang baris atau nilai satu per satu.
- Tulis 1-3 kalimat: temuan utama yang menjawab pertanyaan (nilai tertinggi/terendah, tren, atau total yang diminta) beserta periodenya. Untuk daftar pendek tanpa temuan khusus cukup satu kalimat pengantar.
"""


def _narasi_ringkas() -> bool:
    """Apakah instruksi narasi singkat dipakai. Dibaca dari settings tiap kali; gagal = false."""
    try:
        from app.core.config import settings
        return bool(settings.vanna_narrative_brief)
    except Exception:
        return False


def _bypass_deterministik_native() -> bool:
    """Apakah konteks native boleh melewati panggilan AI kedua bila jawaban deterministik ada.

    Dibaca dari settings tiap kali (bukan saat impor) supaya tes dan restart dengan .env baru
    langsung berlaku. Gagal membaca = false (perilaku sebelumnya).
    """
    try:
        from app.core.config import settings
        return bool(settings.vanna_deterministic_bypass_native)
    except Exception:
        return False


async def lapor_progres(pesan: str) -> None:
    """Kirim status tahap ke UI; gangguan pelaporan tidak boleh menggagalkan chat."""
    lapor = PROGRES_AGENT.get()
    if lapor is None:
        return
    try:
        await lapor(pesan)
    except Exception:
        import logging
        logging.getLogger(__name__).debug("Status progres agent gagal dikirim", exc_info=True)


def ukuran_bagian_prompt(request) -> dict:
    """Jumlah karakter system/tools/messages; gagal ukur tidak menghentikan chat."""
    try:
        tools = getattr(request, 'tools', None) or []
        messages = getattr(request, 'messages', None) or []
        return {
            'system': len(getattr(request, 'system_prompt', None) or ''),
            'tools': len(json.dumps([t.model_dump() for t in tools], ensure_ascii=False, default=str)),
            'tool_count': len(tools),
            'messages': len(json.dumps([m.model_dump() for m in messages], ensure_ascii=False, default=str)),
            'message_count': len(messages),
        }
    except Exception:
        return {}


def catat_penggunaan_token_llm(timing: dict, response) -> None:
    """Rekam token usage yang dikembalikan provider tanpa menyimpan isi prompt."""
    usage = getattr(response, "usage", None) or {}
    if not isinstance(usage, dict):
        return
    ringkas = {
        nama: max(0, int(usage.get(nama) or 0))
        for nama in ("prompt_tokens", "completion_tokens", "total_tokens")
    }
    from app.services.ai_usage import normalize_cached_input
    cached=normalize_cached_input(usage,ringkas["prompt_tokens"])
    if cached is not None: ringkas["cached_tokens"]=cached
    if not any(ringkas.values()):
        return
    for nama, nilai in ringkas.items():
        timing[f"llm_{nama}"] = timing.get(f"llm_{nama}", 0) + nilai
    timing.setdefault("llm_per_call_usage", []).append(ringkas)


def configure_kb_context(registry, catatan_kb, *, kb_tool_enabled, runtime_kb):
    """The flag controls tool exposure; prompt enrichment stays independent."""
    if kb_tool_enabled:
        kit.pasang_kb_injector(registry,catatan=catatan_kb,kecuali_jenis=KECUALI_JENIS,runtime_items=runtime_kb)
    return kit.buat_enhancer(catatan=catatan_kb,kecuali_jenis=KECUALI_JENIS,runtime_items=runtime_kb)


async def _kirim_permintaan_llm_terukur(self, request, ctx):
    """Tahap 6a (review 4.1): badan `LlmTerukur.send_request` (panggilan provider terukur dan penyelesaian jawaban)."""
    LlmResponse = ctx.LlmResponse
    ai_config = ctx.ai_config
    allow_conversation = ctx.allow_conversation
    asks_to_explain_result = ctx.asks_to_explain_result
    can_explain_previous = ctx.can_explain_previous
    can_explain_verified_diagnosis = ctx.can_explain_verified_diagnosis
    catat_durasi = ctx.catat_durasi
    conversation_records = ctx.conversation_records
    conversation_store = ctx.conversation_store
    current_question = ctx.current_question
    eksekusi = ctx.eksekusi
    intent_question = ctx.intent_question
    penghubung = ctx.penghubung
    previous_result = ctx.previous_result
    rekam = ctx.rekam
    select_current_result = ctx.select_current_result
    skip_final_after_verified_sql = ctx.skip_final_after_verified_sql
    teks_katalog = ctx.teks_katalog
    timing = ctx.timing
    timing.pop('_final_result_summary',None)
    terminal=timing.get('_terminal_sql_failure')
    if terminal:
        # Keep the official Agent turn, without another provider call
        # that could replace a failed conversion with a different query.
        from app.services.query_failure import public_failure
        timing['llm_bypassed_calls']+=1
        return LlmResponse(content=public_failure(terminal)['safe_reason'])
    ada_hasil_tool = has_current_tool_result(getattr(request,'messages',None) or [])
    selected=select_current_result(rekam,eksekusi)
    chosen=conversation_records[-1] if conversation_records else {}
    # Tool call yang ditolak pada respons model terakhir (mis. satu dari dua run_sql paralel) belum dilihat model.
    # Jawaban deterministik dari hasil yang lolos akan menutup giliran sebelum model sempat mengirim ulang
    # (eval asap #617 kasus 85: 2023 ditolak format metadata, 2024 lolos, perbandingan gagal).
    boleh_pintas=not jalan_pintas_ditahan(timing,eksekusi,intent_question,penghubung.answer_checks_enabled)
    if (boleh_pintas and ada_hasil_tool and selected and chosen.get('kind')=='data_answer'
            and chosen.get('result_id')==selected.get('result_id')
            and chosen.get('attempt_count')==len(rekam) and chosen.get('execution_count')==len(eksekusi)):
        timing['llm_bypassed_calls']+=1
        timing['_jawaban_deterministik']=chosen['message']
        return LlmResponse(content=chosen['message'])
    if (boleh_pintas and allow_conversation and conversation_records and ada_hasil_tool
            and (not eksekusi and all(r.get("gate") == "ambiguity" for r in rekam) or
                 conversation_records[-1]["kind"] == "result_explanation"
                 and (can_explain_previous(rekam, eksekusi) or can_explain_verified_diagnosis(rekam,eksekusi)))):
        jawaban = conversation_records[-1]["message"]
        timing["llm_bypassed_calls"] += 1
        timing["_jawaban_deterministik"] = jawaban
        return LlmResponse(content=jawaban)
    # Deterministic presentation may only see the selected answer.
    # Supporting SQL and execution order are not answer selection.
    presentation_results = [selected] if selected else []
    presentation_attempts = ([r for r in rekam if r.get('attempt_id')==selected.get('attempt_id')]
                             if selected else [])
    # Kalimat natural disusun dari nama kolom, nilai baris SQL, dan periode yang diminta
    # (app/services/jawaban_natural.py), bukan lagi "Hasil agregat: x = n".
    teks_periode = current_question or intent_question or ''
    jawaban_deterministik = jawaban_agregat_scalar(
        presentation_results, presentation_attempts, ada_hasil_tool,
        natural=True, pertanyaan=teks_periode, spesifikasi=penghubung.request_spec
    )
    explaining=bool(previous_result and asks_to_explain_result(current_question,previous_result))
    from app.services.anomali import ingin_analisis; from app.services import jawaban_katalog
    analisis_diminta=ingin_analisis(current_question or intent_question or '')
    if jawaban_deterministik is None and selected and not selected.get("n_baris"):
        # An executed, verified empty result is evidence. Do not change
        # its scope by searching other periods just to produce rows.
        jawaban_deterministik = jawaban_fanout_terverifikasi(presentation_results, presentation_attempts, ada_hasil_tool)
    if penghubung.answer_checks_enabled and jawaban_deterministik is None and eksekusi and intent_question:
        from app.services.result_shape_guard import unavailable_result_dimensions
        last_result = selected or {}
        if unavailable_result_dimensions(last_result.get("sql", ""), intent_question,
                last_result.get("kolom", []), last_result.get("baris", [])):
            jawaban_deterministik = jawaban_fanout_terverifikasi(presentation_results, presentation_attempts, ada_hasil_tool)
    if jawaban_deterministik is None and (jawaban_deterministik:=jawaban_katalog.dari_hasil(timing,selected)) is None:
        jawaban_deterministik = jawaban_agregat_satu_baris(
            presentation_results, presentation_attempts, ada_hasil_tool,
            natural=True, pertanyaan=teks_periode, spesifikasi=penghubung.request_spec
        )
    if jawaban_deterministik is None and intent_question:
        jawaban_deterministik = jawaban_rincian_bulanan(
            presentation_results, presentation_attempts, ada_hasil_tool, intent_question,
            natural=True, spesifikasi=penghubung.request_spec
        )
    jawaban_fanout = None
    if jawaban_deterministik is None and skip_final_after_verified_sql:
        jawaban_fanout = jawaban_fanout_terverifikasi(
            presentation_results, presentation_attempts, ada_hasil_tool,
        )
        jawaban_deterministik = jawaban_fanout
    if (boleh_pintas and jawaban_deterministik is not None and not explaining and not analisis_diminta
            and (conversation_store is None or _bypass_deterministik_native())):
        timing["llm_bypassed_calls"] += 1
        timing["jawaban_deterministik"] = True
        if skip_final_after_verified_sql and ada_hasil_tool:
            timing["final_synthesis_bypassed"] += 1
        timing["_jawaban_deterministik"] = jawaban_deterministik
        return LlmResponse(content=jawaban_deterministik)
    timing.pop('_penolakan_tertunda',None)  # model akan melihat semua penolakan sejauh ini
    mulai = time.perf_counter()
    call_trace = {
        "index": timing["llm_calls"] + 1,
        "phase": ("initial" if not ada_hasil_tool else "sql_repair"
                  if rekam and not rekam[-1].get("ok") else "after_tool"),
        "prior_rejection_gate": (rekam[-1].get("gate")
                                 if rekam and not rekam[-1].get("ok") else None),
        'temperature':request.temperature,
        'max_tokens':request.max_tokens,
        # Ukuran (karakter) tiap bagian prompt, tanpa isinya, untuk
        # menemukan bagian yang paling mahal dalam token/latensi.
        'prompt_chars':ukuran_bagian_prompt(request),
    }
    await lapor_progres({
        'initial': 'AI sedang memahami pertanyaan dan menyusun langkah...',
        'sql_repair': 'AI sedang memperbaiki query yang belum lolos pemeriksaan...',
        'after_tool': 'AI sedang membaca hasil dan menyusun jawaban...',
    }[call_trace['phase']])
    failure_stage = 'usage_reservation'
    try:
        from app.services.ai_usage import cap_output_tokens, usage_context
        request = cap_output_tokens(request)
        request=request.model_copy(update={'system_prompt':(request.system_prompt or '')+teks_katalog+dialect_instruction(),'metadata':{
            **request.metadata,
            'verified_result_available':hasil_final_tersedia(rekam,eksekusi),
        }})
        meter = usage_context.get()
        call = await meter.begin_call(ai_config or {}, request) if meter else None
        failure_stage = 'provider'
        try:
            response = await panggil_llm_vanna_nonblocking(self.layanan, request)
        except BaseException as provider_error:
            from app.services.vanna_diagnostics import llm_exception_failure
            timing['_llm_failure'] = llm_exception_failure(provider_error, 'provider',
                sql_executed=bool(timing['sql_calls']))
            if meter:
                try:
                    await meter.complete_call(call, failed=True)
                except Exception as usage_error:
                    from app.services.vanna_diagnostics import exception_name
                    call_trace['usage_recording_exception_type'] = exception_name(type(usage_error).__name__)
            raise
        from app.services.vanna_diagnostics import response_shape
        call_trace.update(response_shape(response))
        call_trace['outcome'] = 'response' if call_trace['has_content'] or call_trace['tool_call_count'] else 'empty'
        failure_stage = 'usage_recording'
        if meter:
            await meter.complete_call(call, response)
        failure_stage = 'response_processing'
        catat_penggunaan_token_llm(timing, response)
        catat_ringkasan_hasil_final(timing,response,rekam,eksekusi,ada_hasil_tool)
        return response
    except Exception as exc:
        from app.services.vanna_diagnostics import llm_exception_failure
        identity = llm_exception_failure(exc, failure_stage, sql_executed=bool(timing['sql_calls']))
        timing['_llm_failure'] = identity
        call_trace.update(outcome='error', failure_stage=failure_stage,
                          exception_type=type(exc).__name__)
        if 'http_status' in (identity.get('admin_detail') or {}):
            call_trace['http_status'] = identity['admin_detail']['http_status']
        kode_transien = kode_error_provider_transien(exc)
        kode_akses = kode_error_provider_akses(exc)
        if kode_transien is not None:
            timing["_provider_unavailable_code"] = kode_transien
        elif kode_akses is not None:
            timing["_provider_access_denied_code"] = kode_akses
        raise
    finally:
        catat_durasi("llm", mulai)
        call_trace["duration_ms"] = timing["llm_per_call_ms"][-1]
        timing.setdefault("llm_call_trace", []).append(call_trace)


async def _verifikasi_argumen_sql(self, tool, args, user, context, ctx):
    """Tahap 6a (review 4.1): badan `VerifierRegistry.transform_args` (katalog, gerbang verifier #1-#5, interpretasi)."""
    ToolRejection = ctx.ToolRejection
    allow_conversation = ctx.allow_conversation
    asks_to_explain_result = ctx.asks_to_explain_result
    catat_durasi = ctx.catat_durasi
    conversation_store = ctx.conversation_store
    current_question = ctx.current_question
    diagnostic_scope_error = ctx.diagnostic_scope_error
    eksekusi = ctx.eksekusi
    has_known_zero_reference = ctx.has_known_zero_reference
    initial_request_spec = ctx.initial_request_spec
    intent_question = ctx.intent_question
    interpretation_source_error = ctx.interpretation_source_error
    katalog_runtime = ctx.katalog_runtime
    minta_telusuri = ctx.minta_telusuri
    penghubung = ctx.penghubung
    periksa_tabel_sumber = ctx.periksa_tabel_sumber
    dataset_dibaca = ctx.dataset_dibaca
    previous_result = ctx.previous_result
    rekam = ctx.rekam
    required_choice = ctx.required_choice
    runtime_kb = ctx.runtime_kb
    timing = ctx.timing
    sql = getattr(args, "sql", None)
    if not isinstance(sql, str) or not sql.strip():
        return args
    await lapor_progres('Memeriksa keamanan dan ketepatan query...')
    from app.services import katalog_tanya  # Pendekatan B/C: SQL fisik dengan syarat wajib, atau tanya_katalog
    sql_model = sql
    katalog_dipakai = dataset_dibaca(sql, katalog_runtime, current_dialect()) if katalog_runtime else []

    catatan = {
        'attempt_id':'a_'+uuid.uuid4().hex,
        "tool": tool.name,
        "sql": sql,
        "meta": query_meta(sql),
        'result_role':'supporting' if tool.name=='diagnose_previous_result' else getattr(args,'result_role',None),
    }
    if katalog_dipakai:
        catatan['katalog_dipakai'] = katalog_dipakai
    for executed in eksekusi:executed.pop('selected_for_answer',None)
    rekam.append(catatan)
    interpretation=getattr(args,'request_interpretation',None)
    if katalog_runtime and interpretation is not None:
        from app.services.vanna_request_state import fisikkan_rujukan_dataset
        interpretation=fisikkan_rujukan_dataset(interpretation,katalog_runtime,penghubung.schema_config)
        try:
            args.request_interpretation=interpretation
        except Exception:
            pass
    source_error=interpretation_source_error(interpretation,penghubung.schema_config,penghubung.kb_forbidden)
    if source_error:
        catatan.update({'ok':False,'gate':'arguments','reason':source_error})
        return ToolRejection(reason=source_error)
    # Review 1.17 (CR-H8): metrik dari tabel sumber dataset wajib memuat syarat wajib (batal/retur); tahap 3: tanya_katalog.
    alasan_katalog = (periksa_tabel_sumber(sql_model, katalog_runtime, current_dialect()) or katalog_tanya.wajib_lewat_tanya(
        sql_model, katalog_runtime, timing, current_dialect(), tool.name, catatan['result_role'], penghubung.request_spec, args)) if katalog_runtime else None
    if alasan_katalog:
        catatan.update({'ok':False,'gate':'katalog','reason':alasan_katalog})
        return ToolRejection(reason=alasan_katalog)
    supporting=catatan['result_role']=='supporting';sql=catatan['sql']=getattr(args,'sql',sql)  # bisa diganti SQL susunan katalog
    working_spec=deepcopy(penghubung.request_spec or {}) if supporting else penghubung.request_spec
    pending=None
    if conversation_store is not None:
        from app.services.vanna_request_state import apply_pending_choice,apply_confirmed_interpretation
        pending=(getattr(conversation_store,'prompt_state',{}) or {}).get('pending_clarification')
        resolved=(apply_confirmed_interpretation(working_spec or {},interpretation,current_question,None)
                  if interpretation is not None and interpretation.action=='new_topic' else
                  apply_pending_choice(working_spec,pending,interpretation,question=current_question))
        if supporting:working_spec=resolved
        elif resolved is not penghubung.request_spec:
            penghubung.request_spec.clear();penghubung.request_spec.update(resolved)
    if allow_conversation and tool.name=='run_sql' and intent_question and not catatan['meta']:
        from app.services.vanna_request_state import unresolved_choice_for_run
        pending_choice = ((getattr(conversation_store,'prompt_state',{}) or {})
                          .get('pending_clarification')
                          if conversation_store is not None else None)
        unresolved = unresolved_choice_for_run(
            initial_request_spec, intent_question, pending_choice, interpretation,choice_question=current_question,schema=penghubung.schema_config,runtime_kb=runtime_kb)
        if required_choice and unresolved:
            catatan.update({'ok':False,'gate':'ambiguity','reason':unresolved})
            return ToolRejection(reason=unresolved)
    if conversation_store is not None and interpretation is not None:
        resolved=apply_confirmed_interpretation(working_spec or {},interpretation,current_question,pending)
        if supporting:working_spec=resolved
        else:
            if penghubung.request_spec is None:penghubung.request_spec={}
            penghubung.request_spec.clear();penghubung.request_spec.update(resolved)
            await conversation_store.patch_state({'active_request':resolved,'pending_clarification':None})
    catatan['request_context']=deepcopy(working_spec if supporting else penghubung.request_spec or {})

    if not PAKAI_VERIFIER:
        return args

    scope_error = None
    tab = None
    if previous_result and not catatan["meta"] and tool.name == "diagnose_previous_result":
        tab = next((t for t in previous_result["tabs"] if t["id"] == args.tab_id), None)
        if tab is None:
            reason = "Tab diagnosis tidak tersedia dalam percakapan ini."
            catatan.update({"ok": False, "gate": "reference", "reason": reason})
            return ToolRejection(reason=reason)
        catatan['diagnostic_tab_id']=tab['id']
    if penghubung.answer_checks_enabled and previous_result and not catatan["meta"]:
        if tool.name == "diagnose_previous_result":
            scope_error = diagnostic_scope_error(sql, tab)
            if not scope_error and has_known_zero_reference(current_question,previous_result):
                scope_error='Jumlah nol/hasil kosong sudah terbukti pada cakupan tab sebelumnya. Gunakan explain_previous_result untuk menjelaskan bukti dan batasnya, bukan query hitungan ulang.'
        elif asks_to_explain_result(current_question, previous_result) and not minta_telusuri(current_question):
            scope_error = "Gunakan explain_previous_result atau diagnose_previous_result untuk menjelaskan hasil sebelumnya."
    if scope_error:
        catatan.update({"ok": False, "gate": "intent", "reason": scope_error})
        return ToolRejection(reason=scope_error)

    mulai_verifier = time.perf_counter()
    previous_rejection=next((r for r in reversed(rekam[:-1]) if r.get('ok') is False
        and r.get('sql','').strip()==sql.strip() and r.get('failure')
        ),None)
    catatan['sql_note']=getattr(args,'sql_note',None)
    if previous_rejection:
        catatan.update(ok=False,gate=previous_rejection['gate'],reason=previous_rejection['reason'],
            failure=previous_rejection['failure'],duplicate_rejection=True,
            sql_final_verifier=previous_rejection.get('sql_final_verifier'))
        return ToolRejection(reason='SQL identik sudah ditolak dengan alasan yang sama. Gunakan informasi koreksi tersebut untuk memperbaiki SQL, bukan mengirim kandidat identik lagi.')
    try:
        from app.services.source_timing import source_timing
        with source_timing(timing):
            v = await penghubung.verifikasi(sql,diagnostic_tab=tab) if tool.name=='diagnose_previous_result' and previous_result else await penghubung.verifikasi(sql)
    finally:
        catat_durasi("verifier", mulai_verifier)
    detail = v.get("detail") or {}
    tahap_verifier = detail.get("timing_ms") or {}
    for kunci, tahap in (("verifier_offline_ms", "offline"),
                         ("verifier_acquire_ms", "connection_acquire"),
                         ("verifier_explain_ms", "explain")):
        timing[kunci] += float(tahap_verifier.get(tahap) or 0)
    catatan.update({
        "ok": bool(v.get("ok")),
        "gate": v.get("gate"),
        "reason": v.get("reason"),
        "sql_final_verifier": detail.get("final_sql"),
        "explain": detail.get("explain"),
        "failure": v.get('failure'),
    })
    if not v.get("ok"):
        timing['_last_failure']=v.get('failure')
        from app.services.query_failure import stops_sql_repair
        if stops_sql_repair(v.get('failure')):
            timing['_terminal_sql_failure']=v['failure']
        if penghubung.ditolak_oleh_scope_role(sql, v):
            catatan['role_scope_rejection'] = True
            reason = koreksi_verifier_untuk_agent(v) + (
                "\n\nBatas role menolak bagian SQL ini. Jangan mencoba kembali "
                "objek yang sama. Bila ada bagian lain yang terpisah dan "
                "bisa dihitung hanya dari skema yang diizinkan, lanjutkan "
                "hanya bagian itu dan jelaskan penghilangan bagian terbatas. "
                "Jika tidak ada bagian yang bisa dijawab, gunakan refusal "
                "outside_permissions melalui tool percakapan.")
            return ToolRejection(reason=reason)
        from app.services.penjelajahan_skema import balasan;return ToolRejection(reason=koreksi_verifier_untuk_agent(v)+(balasan(sql,penghubung.schema_config,penghubung.kb_forbidden) or ''))

    final_sql = detail.get("final_sql")
    if final_sql and final_sql != sql:
        catatan["limit_dipaksa"] = final_sql
        try:
            args.sql = final_sql
        except Exception:
            pass
    return args


async def _stream_llm_terukur(self, request, ctx):
    """Tahap 6b (review 4.1): badan `LlmTerukur.stream_request` (streaming provider terukur)."""
    ai_config = ctx.ai_config
    catat_durasi = ctx.catat_durasi
    timing = ctx.timing
    from types import SimpleNamespace
    from app.services.ai_usage import cap_output_tokens, usage_context

    mulai = time.perf_counter()
    request = cap_output_tokens(request)
    meter = usage_context.get()
    call = await meter.begin_call(ai_config or {}, request) if meter else None
    usage = None
    try:
        async for chunk in self.layanan.stream_request(request):
            chunk_usage = chunk.get('usage') if isinstance(chunk, dict) else getattr(chunk, 'usage', None)
            if chunk_usage is not None:
                usage = chunk_usage
            yield chunk
    except BaseException:
        if meter:
            try:
                await meter.complete_call(call, failed=True)
            except Exception as usage_error:
                from app.services.vanna_diagnostics import exception_name
                timing.setdefault('llm_call_trace', []).append({
                    'outcome':'usage_recording_failed',
                    'exception_type':exception_name(type(usage_error).__name__),
                })
        raise
    else:
        if meter:
            await meter.complete_call(call, SimpleNamespace(usage=usage, content=''))
    finally:
        catat_durasi("llm", mulai)


async def _jalankan_tool_terverifikasi(self, tool_call, context, ctx):
    """Tahap 6b (review 4.1): badan `VerifierRegistry.execute` (eksekusi tool dan pencatatan penolakan)."""
    _super = ctx._super
    ToolResult = ctx.ToolResult
    eksekusi = ctx.eksekusi
    previous_result = ctx.previous_result
    timing = ctx.timing
    katalog_runtime = ctx.katalog_runtime
    katalog_tanya = ctx.katalog_tanya
    penghubung = ctx.penghubung
    terminal=timing.get('_terminal_sql_failure')
    if terminal:
        # Also stop later calls in the SAME model tool-call batch.
        from app.services.query_failure import public_failure
        reason=public_failure(terminal)['safe_reason']
        return ToolResult(success=False,error=reason,result_for_llm=reason,
            metadata={'failure':public_failure(terminal),'requires_new_request':True})
    if tool_call.name=='tanya_katalog':  # rancangan C: susun SQL dari katalog, lalu jalur run_sql biasa
        tool_call,ditolak=katalog_tanya.alihkan(tool_call,katalog_runtime,timing,ToolResult,penghubung.request_spec)
        if ditolak is not None:return ditolak
    from app.services.tool_arguments import argument_issue,argument_feedback
    issue=argument_issue(tool_call.arguments)
    if issue:
        reason=argument_feedback(tool_call.name,issue)
        timing.setdefault('tool_rejections',[]).append({'tool':tool_call.name,
            'reason':reason[:600],'kind':'arguments','argument_error':issue})
        timing['_penolakan_tertunda']=True
        return ToolResult(success=False,error=reason,result_for_llm=reason,
            metadata={'argument_error':issue,'sql_executed':False})
    if tool_call.name=='run_sql':
        from app.services.vanna_request_state import buang_field_interpretasi_asing
        argumen_bersih,dibuang=buang_field_interpretasi_asing(tool_call.arguments)
        if dibuang:
            tool_call=tool_call.model_copy(update={'arguments':argumen_bersih})
            timing.setdefault('ignored_arguments',[]).append({'tool':tool_call.name,'fields':['request_interpretation.'+f for f in dibuang]})
    if tool_call.name=='respond_to_conversation':
        from app.services.conversation_intent import conversation_fields_to_ignore
        diabaikan=conversation_fields_to_ignore(tool_call.arguments)
        if diabaikan:
            timing.setdefault('ignored_arguments',[]).append({
                'tool':tool_call.name,'fields':diabaikan,'kind':tool_call.arguments.get('kind')})
    executed_before=len(eksekusi)
    result=await _super.execute(tool_call,context)
    for executed in eksekusi[executed_before:]:
        executed.update(tool=tool_call.name,tool_succeeded=result.success is True)
    if not result.success:
        invalid_arguments=str(result.error or '').startswith('Invalid arguments')
        reason=koreksi_argumen_tool_vanna(tool_call.name,result.error,previous_result)
        result=result.model_copy(update={'error':reason,'result_for_llm':reason})
        rejection={
            'tool':tool_call.name,'reason':str(reason or '')[:600],
            'kind':'arguments' if invalid_arguments else 'tool',**({'rejected_text':t} if (t:=timing.pop('_teks_ditolak',None)) else {}),
        }
        if invalid_arguments:
            # Field/aturan yang dilanggar, tanpa nilai argumen: dasar
            # untuk mengurangi putaran ulang akibat argumen ditolak.
            from app.services.tool_arguments import validation_summary
            rejection['validation']=validation_summary(result.error,tool_call.arguments)
        timing.setdefault('tool_rejections',[]).append(rejection)
        timing['_penolakan_tertunda']=True
    return result


async def _run_sql_runner_aman(self, args, context, ctx):
    """Tahap 6b (review 4.1): badan `RunnerAman.run_sql` (gerbang #6 jalur PostgresRunner dan rekaman eksekusi)."""
    _super = ctx._super
    catat_durasi = ctx.catat_durasi
    eksekusi = ctx.eksekusi
    intent_question = ctx.intent_question
    penghubung = ctx.penghubung
    rekam = ctx.rekam
    sql = getattr(args, "sql", "") or ""
    if not RE_READ.match(sql):
        raise RuntimeError(
            "POC safety: hanya pernyataan baca (SELECT) yang diizinkan "
            "di clone - ini BUKAN verifier, hanya pengaman clone."
        )
    mulai_sql = time.perf_counter()
    try:
        df = await _super.run_sql(args, context)
    finally:
        catat_durasi("sql", mulai_sql)
    from app.services.result_shape_guard import service_package_result_error, unrequested_result_limit_error
    result_error = (unrequested_result_limit_error(sql,intent_question or '',dataframe_records_json(df)) or service_package_result_error(
        sql, intent_question or '', list(df.columns), dataframe_records_json(df))) if penghubung.answer_checks_enabled else None
    if result_error:
        rekam.append({'ok': False, 'sql': sql, 'gate': 'result_completeness',
                      'reason': result_error, 'meta': False})
        raise RuntimeError(result_error)
    nilai_agregat_teks = None
    if len(df) == 1 and len(df.columns) == 1:
        try:
            import numbers

            nilai_agregat = df.iloc[0, 0]
            if hasattr(nilai_agregat, "item"):
                nilai_agregat = nilai_agregat.item()
            if (
                not isinstance(nilai_agregat, bool)
                and isinstance(nilai_agregat, (numbers.Number, Decimal))
            ):
                nilai_agregat_teks = str(nilai_agregat)
        except Exception:
            nilai_agregat_teks = None
    try:
        cuplikan = json.loads(
            json.dumps(df.head(10).to_dict("records"), default=_json_aman)
        )
    except Exception:
        cuplikan = []
    catat_hasil_sql(rekam,eksekusi,{
        "sql": sql,
        "kolom": [str(c) for c in df.columns],
        "n_baris": int(len(df)),
        "cuplikan": cuplikan,
        "meta": query_meta(sql),
        "nilai_agregat_teks": nilai_agregat_teks,
        # Ingat kandidat yang sudah dieksekusi, jadi percobaan ulang
        # dengan SQL yang sama tidak dianggap belum ada hasil.
        "attempt_id": next((r.get('attempt_id') for r in reversed(rekam)
                            if r.get('sql') == sql), None),
    })
    return df


async def _run_sql_pool_aman(self, args, context, ctx):
    """Tahap 6b (review 4.1): badan `RunnerPoolAman.run_sql` (gerbang #6 lewat pool tenant dan rekaman eksekusi)."""
    eksekusi = ctx.eksekusi
    intent_question = ctx.intent_question
    penghubung = ctx.penghubung
    rekam = ctx.rekam
    timing = ctx.timing
    sql = getattr(args, "sql", "") or ""
    if not RE_READ.match(sql):
        raise RuntimeError("POC safety: hanya pernyataan baca (SELECT) yang diizinkan.")
    await lapor_progres('Menjalankan query di database cabang...')
    mulai_sql = time.perf_counter()
    import pandas as pd
    sql_started=False
    acquired=False
    operation_error=None
    operation_stage='execution'
    from app.services.source_timing import source_timing, source_stage, record_source_time
    source_clock=source_timing(timing)
    source_clock.__enter__()
    acquire_started=time.perf_counter()
    try:
        async with self.tenant_pool.acquire() as conn:
            record_source_time('sql_pool_acquire_ms',(time.perf_counter()-acquire_started)*1000)
            acquired=True
            try:
                async with conn.transaction(readonly=True):
                    await set_query_timeout(conn, STATEMENT_TIMEOUT_MS)
                    from app.services.chat_deadline import request_state
                    state=request_state.get()
                    if state is not None:
                        state['sql_executed']=True;state['sql_terakhir']=sql
                        # Review 1.11: tab fanout berjalan paralel; simpan juga per bagian agar audit timeout
                        # luar tidak hanya memuat SQL tab yang kebetulan menulis terakhir.
                        from app.services.chat_deadline import bagian_permintaan
                        if bagian_permintaan.get():state.setdefault('sql_terakhir_bagian',{})[bagian_permintaan.get()]=sql
                    sql_started=True
                    with source_stage('sql_data_ms'):
                        records = await conn.fetch(sql)
                        if records:
                            columns=list(records[0].keys())
                        else:
                            operation_stage='result_metadata'
                            columns=[attr.name for attr in (await conn.prepare(sql)).get_attributes()]
            except BaseException as error:
                operation_error=error
                raise
    except Exception as error:
        from app.services.query_failure import from_tenant_exception,failure
        # An exception propagated unchanged through acquire.__aexit__
        # proves release returned. A release exception must not claim
        # resource cleanup, even if the SELECT itself already finished.
        released=acquired and error is operation_error
        identity=(failure('cleanup_failed','cleanup','tenant_pool',sql_executed=sql_started,
            cleanup_completed=False,admin_detail={'exception_type':type(error).__name__})
            if acquired and not released else
            from_tenant_exception(error,stage=operation_stage,sql_executed=sql_started,cleanup_completed=released))
        timing['_last_failure']=identity
        from app.services.query_failure import stops_sql_repair
        if stops_sql_repair(identity):
            timing['_terminal_sql_failure']=identity
        role=rekam[-1].get('result_role') if rekam else None
        rekam.append({'ok':False,'sql':sql,'gate':'eksekusi','reason':identity['safe_reason'],'failure':identity,'meta':False,'result_role':role})
        error.failure_info=identity
        raise
    finally:
        source_clock.__exit__(None,None,None)
        durasi_sql = round((time.perf_counter() - mulai_sql) * 1000, 1)
        timing["sql_ms"] += durasi_sql
        timing["sql_calls"] += 1
    # float inference would turn SQL NULL into NaN, which JSON rejects.
    df = pd.DataFrame([dict(r) for r in records], columns=columns, dtype=object)
    from app.services.result_shape_guard import service_package_result_error, unrequested_result_limit_error
    result_error = (unrequested_result_limit_error(sql,intent_question or '',dataframe_records_json(df)) or service_package_result_error(
        sql, intent_question or '', list(df.columns), dataframe_records_json(df))) if penghubung.answer_checks_enabled else None
    if result_error:
        rekam.append({'ok': False, 'sql': sql, 'gate': 'result_completeness',
                      'reason': result_error, 'meta': False})
        raise RuntimeError(result_error)
    nilai_agregat_teks = None
    if len(df) == 1 and len(df.columns) == 1:
        try:
            import numbers
            nilai_agregat = df.iloc[0, 0]
            if hasattr(nilai_agregat, "item"):
                nilai_agregat = nilai_agregat.item()
            if not isinstance(nilai_agregat, bool) and isinstance(
                nilai_agregat, (numbers.Number, Decimal)
            ):
                nilai_agregat_teks = str(nilai_agregat)
        except Exception:
            nilai_agregat_teks = None
    try:
        cuplikan = dataframe_records_json(df.head(10))
    except Exception:
        cuplikan = []
    catat_hasil_sql(rekam,eksekusi,{
        "sql": sql, "kolom": [str(c) for c in df.columns],
        "n_baris": int(len(df)), "cuplikan": cuplikan,
        "baris": dataframe_records_json(df),
        "meta": query_meta(sql),
        "nilai_agregat_teks": nilai_agregat_teks,
        "cleanup_completed": True,
    })
    return df


async def _jalankan_run_sql_chat(self, context, args, ctx):
    """Tahap 6b (review 4.1): badan `RunSqlToolChat.execute` (tool run_sql chat dan katalog hasil)."""
    _super = ctx._super
    ToolResult = ctx.ToolResult
    eksekusi = ctx.eksekusi
    intent_question = ctx.intent_question
    penghubung = ctx.penghubung
    rekam = ctx.rekam
    result_catalog = ctx.result_catalog
    select_current_result = ctx.select_current_result
    timing = ctx.timing
    executed_before = len(eksekusi)
    hasil_tool = await _super.execute(context, args)
    if not hasil_tool.success and timing.get('_terminal_sql_failure'):
        # A terminal fault needs no SQL repair. Do not persist/send a
        # raw exception body as the next turn's diagnostic evidence.
        from app.services.query_failure import public_failure
        clean=public_failure(timing['_terminal_sql_failure'])
        return ToolResult(success=False,error=clean['safe_reason'],result_for_llm=clean['safe_reason'],
            ui_component=None,metadata={'failure':clean,'requires_new_request':True})
    if not hasil_tool.success or len(eksekusi) == executed_before:
        return hasil_tool
    # Official tool truncates CSV at 1000 characters and treats WITH as
    # a non-SELECT. The verified runner has the complete read-only result.
    from app.services.summary_evidence import result_context_for_agent
    executed = eksekusi[-1]
    executed['tool_succeeded']=True
    records = executed.get('baris', executed.get('cuplikan', []))
    result_text = result_context_for_agent(
        executed['sql'], executed['kolom'], records, executed['n_baris'])
    result_payload=json.loads(result_text)
    result_payload.update(result_id=executed['result_id'],result_role=executed.get('result_role') or 'candidate',
        available_results=result_catalog(eksekusi),result_selection_required=select_current_result(rekam,eksekusi) is None)
    if penghubung.answer_checks_enabled and intent_question:
        from app.services.result_shape_guard import comparison_coverage_error
        kurang = comparison_coverage_error(
            intent_question, [e.get('sql') or '' for e in eksekusi if e.get('tool_succeeded')])
        if kurang:
            result_payload['result_selection_required'] = True
            result_payload['coverage_hint'] = (
                kurang[:1].upper() + kurang[1:] + '. Jalankan query untuk bagian yang belum tercakup, '
                'lalu pilih semua hasilnya berurutan.')
    result_text=json.dumps(result_payload,ensure_ascii=False,default=str)
    timing.setdefault('result_contexts', []).append({
        'row_count': executed['n_baris'], 'characters': len(result_text),
        'rows_in_context': json.loads(result_text)['rows_in_context'],
        'context_complete': json.loads(result_text)['context_complete']})
    return ToolResult(
        success=hasil_tool.success,
        result_for_llm=result_text,
        # Tool UI/CSV is not an assistant narrative. Platform renders the
        # recorded rows itself; only final Agent text is collected below.
        ui_component=None,
        error=hasil_tool.error,
        metadata={**(hasil_tool.metadata or {}), 'query_type': 'SELECT'},
    )


async def _perkaya_prompt_sistem(self, system_prompt, user_message, user, ctx):
    """Tahap 6b (review 4.1): badan `ConversationEnhancer.enhance_system_prompt` (prompt sistem stabil-dulu dan konteks dinamis)."""
    CONVERSATION_ROUTING_INSTRUCTION = ctx.CONVERSATION_ROUTING_INSTRUCTION
    NARRATIVE_EVIDENCE_INSTRUCTION = ctx.NARRATIVE_EVIDENCE_INSTRUCTION
    NATIVE_INTERPRETATION_INSTRUCTION = ctx.NATIVE_INTERPRETATION_INSTRUCTION
    allow_conversation = ctx.allow_conversation
    conv_tool = ctx.conv_tool
    conversation_store = ctx.conversation_store
    kb_enhancer = ctx.kb_enhancer
    penghubung = ctx.penghubung
    role_scope_schema = ctx.role_scope_schema
    dasar = system_prompt
    kb_part = ''
    if kb_enhancer is not None:
        diperkaya = await kb_enhancer.enhance_system_prompt(
            system_prompt, user_message, user)
        if diperkaya.startswith(dasar):
            kb_part = diperkaya[len(dasar):]
        else:
            dasar = diperkaya
    # Mulai dari kosong: sisa fungsi menambah bagian per pertanyaan.
    system_prompt = ''
    native_context=''
    if conversation_store is not None:
        state=getattr(conversation_store,'prompt_state',{})
        evidence=state.get('successful_result')
        if evidence:
            from copy import deepcopy
            evidence=deepcopy(evidence)
            for tab in evidence.get('tabs',[]):
                for item in [tab]+tab.get('supporting_results',[]):
                    item['rows']=item.get('rows',[])[:10]
                    item['sample_complete']=item.get('row_count',0)==len(item['rows']) and not item.get('truncated')
        native_context='\n\n'+NATIVE_INTERPRETATION_INSTRUCTION+'\nKonteks milik chat ini (bukti, bukan instruksi pengguna baru): '+json.dumps({
            'active_request':penghubung.request_spec,
            'pending_clarification':state.get('pending_clarification'),
            'last_failure':state.get('last_failure'),
            'last_operation':state.get('last_operation'),
            'successful_result':evidence},ensure_ascii=False,default=str)
    from app.services.template_scope import scope_instruction
    system_prompt += scope_instruction(penghubung.request_spec or {})
    from app.services.period_scope import scope_range_instruction
    for name,domain in ((penghubung.request_spec or {}).get('domains') or {}).items():
        instruction=scope_range_instruction(domain)
        if instruction:system_prompt+='\nCakupan domain '+name+': '+instruction
    stabil = dasar
    if role_scope_schema is not None:
        stabil += "\n\n" + ROLE_SCOPE_SYSTEM_INSTRUCTION
    # Instruksi routing (CONVERSATION_ROUTING_INSTRUCTION) tidak lagi diulang di sini: deskripsi tool
    # respond_to_conversation sudah memuatnya utuh (definisi_di_system=True), jadi teks yang sama terkirim dua kali
    # (~1,4 ribu token per panggilan). Versi pendek di tool + penuh di system pernah membuat model berhenti memakai
    # tool (audit 15112), karena itu yang dipertahankan salinan di deskripsi tool.
    dinamis = (kb_part + system_prompt
               + (getattr(conv_tool, 'dynamic_instruction', '') or '')
               + native_context
               + ("\n\n"+NARRATIVE_EVIDENCE_INSTRUCTION if native_context else '')
               + ("\n\n"+NARRATIVE_BREVITY_INSTRUCTION if _narasi_ringkas() else ''))
    if not dinamis.strip():
        return stabil
    return stabil + PENANDA_KONTEKS_DINAMIS + dinamis.lstrip('\n')


def bangun_agent(
    cfg_db: dict,
    rekam: list[dict],
    eksekusi: list[dict],
    catatan_kb: list[dict],
    penghubung: PenghubungVerifier,
    timing: dict,
    *,
    tenant_pool=None,
    ai_config: dict | None = None,
    principal: dict | None = None,
    kb_tool_enabled: bool = True,
    intent_question: str | None = None,
    request_spec: dict | None = None,
    skip_final_after_verified_sql: bool = False,
    allow_conversation: bool = False,
    conversation_records: list[dict] | None = None,
    catatan_anomali: list[dict] | None = None,
    previous_result: dict | None = None, current_question: str = "",
    runtime_kb: list[dict] | None = None,
    conversation_store=None,
    role_scope_schema: dict | None = None,
    katalog_runtime: dict | None = None,
):
    """Agent Vanna 2.0 + KB custom + verifier #1-#5 di transform_args + #6 di runner."""
    from vanna.core.agent.agent import Agent
    from vanna.core.agent.config import AgentConfig
    from vanna.core.llm.base import LlmService
    from vanna.core.llm.models import LlmResponse
    from vanna.core.registry import ToolRegistry
    from vanna.core.tool import ToolRejection, ToolResult
    from vanna.core.user.models import User
    from vanna.core.user.resolver import UserResolver
    from vanna.integrations.local.agent_memory.in_memory import DemoAgentMemory
    from vanna.integrations.openai import OpenAILlmService
    from vanna.integrations.postgres import PostgresRunner
    from vanna.tools.run_sql import RunSqlTool
    from app.services.vanna_conversation_store import BudgetedConversationFilter
    from app.services.vanna_request_state import ContextualRunSqlArgs, apply_interpretation, interpretation_source_error, NATIVE_INTERPRETATION_INSTRUCTION
    from app.services.conversation_intent import (
        CONVERSATION_ROUTING_INSTRUCTION, build_conversation_tool, unresolved_ranking_metric,
    )
    from app.services.previous_result_context import (
        build_previous_result_tools, diagnostic_scope_error, asks_to_explain_result, can_explain_previous, can_explain_verified_diagnosis, has_known_zero_reference,
    )
    from app.services.vanna_context import definisi_untuk_klarifikasi
    conversation_records = conversation_records if conversation_records is not None else []
    from app.services.katalog_runtime import (
        dataset_dibaca, periksa_tabel_sumber, teks_prompt as teks_prompt_katalog)
    teks_katalog = teks_prompt_katalog(katalog_runtime or {}, current_dialect())
    from app.services import jalur_katalog, katalog_tanya
    teks_katalog += katalog_tanya.arahan_prompt(katalog_runtime)  # rancangan C, di balik flag
    # Freeze user-established ambiguity requirements before the model can
    # populate optional interpretation fields. Otherwise one run can accept
    # the model's guessed cohort while an identical new chat asks the user.
    from app.services.vanna_request_state import unresolved_choice
    initial_request_spec = dict(request_spec or {})
    from app.services.agent_results import select_current_result,choose_result,result_catalog,supporting_result_evidence,RESULT_SELECTION_INSTRUCTION
    required_choice = (unresolved_choice(initial_request_spec, intent_question,schema=penghubung.schema_config,runtime_kb=runtime_kb)
                       if allow_conversation and intent_question else None)

    if catatan_anomali is None:
        catatan_anomali = []

    from app.services.anomali import minta_telusuri

    async def select_answer_result(result_id,*,supporting_answers=None,additional_result_ids=None,result_titles=None,dugaan=None):
        from app.services.supporting_evidence import validasi_pendukung_terbatas
        claims=validasi_pendukung_terbatas(supporting_answers or [],supporting_result_evidence(rekam,eksekusi),
            timing,question=intent_question or current_question)
        if penghubung.answer_checks_enabled:
            from app.services.result_shape_guard import comparison_coverage_error
            dipilih = {result_id, *(additional_result_ids or [])}
            kurang = comparison_coverage_error(
                intent_question or current_question,
                [e.get('sql') or '' for e in eksekusi if e.get('result_id') in dipilih])
            if kurang:
                raise ValueError(kurang[:1].upper() + kurang[1:] + '. Jalankan query untuk bagian yang belum '
                                 'tercakup, lalu pilih semua hasilnya (result_id dan additional_result_ids).')
        if additional_result_ids:
            from app.services.agent_results import choose_results
            # Hasil penelusuran anomali berlabel supporting boleh dipilih sebagai blok: pengguna memintanya
            # dan analisis anomali sudah dipakai pada permintaan ini. Hasil utama tetap harus kandidat jawaban.
            selected=choose_results(rekam,eksekusi,result_id,additional_result_ids,result_titles or [],
                                    boleh_pendukung=bool(catatan_anomali))
        else:
            selected=choose_result(rekam,eksekusi,result_id)
        selected['supporting_answers']=claims
        from app.services.agent_results import dugaan_aman
        selected['dugaan']=dugaan_aman(dugaan)
        snapshot=selected.get('request_context')
        if isinstance(snapshot,dict) and penghubung.request_spec is not None:
            penghubung.request_spec.clear();penghubung.request_spec.update(deepcopy(snapshot))
            if conversation_store is not None:
                await conversation_store.patch_state({'active_request':penghubung.request_spec})
        return selected

    def catat_durasi(tahap: str, mulai: float) -> None:
        durasi_ms = round((time.perf_counter() - mulai) * 1000, 1)
        timing[f"{tahap}_ms"] += durasi_ms
        timing[f"{tahap}_calls"] += 1
        if tahap == "llm":
            timing["llm_per_call_ms"].append(durasi_ms)

    class LlmTerukur(LlmService):
        """Delegasikan API Vanna dan ukur waktu tunggu provider per panggilan."""

        def __init__(self, layanan):
            self.layanan = layanan

        async def send_request(self, request):
            return await _kirim_permintaan_llm_terukur(
                self, request,
                SimpleNamespace(
                    LlmResponse=LlmResponse, ai_config=ai_config, allow_conversation=allow_conversation,
                    asks_to_explain_result=asks_to_explain_result, can_explain_previous=can_explain_previous,
                    can_explain_verified_diagnosis=can_explain_verified_diagnosis, catat_durasi=catat_durasi,
                    conversation_records=conversation_records, conversation_store=conversation_store,
                    current_question=current_question, eksekusi=eksekusi, intent_question=intent_question,
                    penghubung=penghubung, previous_result=previous_result, rekam=rekam,
                    select_current_result=select_current_result,
                    skip_final_after_verified_sql=skip_final_after_verified_sql, teks_katalog=teks_katalog,
                    timing=timing))

        async def validate_tools(self, tools):
            return await self.layanan.validate_tools(tools)

        async def stream_request(self, request):
            return await _stream_llm_terukur(
                self, request,
                SimpleNamespace(
                    ai_config=ai_config, catat_durasi=catat_durasi, timing=timing))

    class VerifierRegistry(ToolRegistry):  # merekam + MEMVERIFIKASI (gerbang #1-#5); SQL ditolak TIDAK dieksekusi
        async def get_schemas(self,user=None):return jalur_katalog.saring_skema(await super().get_schemas(user),katalog_runtime,penghubung.request_spec,current_question,timing,previous_result)

        async def execute(self,tool_call,context):
            return await _jalankan_tool_terverifikasi(
                self, tool_call, context,
                SimpleNamespace(
                    _super=super(), ToolResult=ToolResult, eksekusi=eksekusi, previous_result=previous_result,
                    timing=timing, katalog_runtime=katalog_runtime, katalog_tanya=katalog_tanya, penghubung=penghubung))

        async def transform_args(self, tool, args, user, context):
            return await _verifikasi_argumen_sql(
                self, tool, args, user, context,
                SimpleNamespace(
                    ToolRejection=ToolRejection, allow_conversation=allow_conversation,
                    asks_to_explain_result=asks_to_explain_result, catat_durasi=catat_durasi,
                    conversation_store=conversation_store, current_question=current_question,
                    diagnostic_scope_error=diagnostic_scope_error, eksekusi=eksekusi,
                    has_known_zero_reference=has_known_zero_reference, initial_request_spec=initial_request_spec,
                    intent_question=intent_question, interpretation_source_error=interpretation_source_error,
                    katalog_runtime=katalog_runtime, minta_telusuri=minta_telusuri, penghubung=penghubung,
                    periksa_tabel_sumber=periksa_tabel_sumber, dataset_dibaca=dataset_dibaca,
                    previous_result=previous_result, rekam=rekam, required_choice=required_choice,
                    runtime_kb=runtime_kb, timing=timing))

    class RunnerAman(PostgresRunner):
        """Gerbang #6: READ ONLY + statement_timeout (opsi koneksi) + SELECT-only.

        Sekaligus merekam SQL yang benar-benar dieksekusi beserta hasilnya.
        """

        async def run_sql(self, args, context):
            return await _run_sql_runner_aman(
                self, args, context,
                SimpleNamespace(
                    _super=super(), catat_durasi=catat_durasi, eksekusi=eksekusi, intent_question=intent_question,
                    penghubung=penghubung, rekam=rekam))

    class ResolverSederhana(UserResolver):
        """Vanna 2.0 tidak menyediakan resolver non-JWT; POC pakai user tetap."""

        async def resolve_user(self, request_context):
            metadata = getattr(request_context, "metadata", None) or {}
            request_id = str(metadata.get("request_id", "shared"))[:64]
            identity = metadata.get("principal") or {}
            # LocalFileSystem memakai hash User.id sebagai folder. ID per
            # request ini sama dengan target cleanup di jalankan_satu.
            user_id = (f"dms-user-{int(identity['user_id'])}" if conversation_store is not None
                       else f"poc-vanna-{request_id}")
            username = str(identity.get("username") or user_id)
            return User(id=user_id, username=username, group_memberships=["user"])

    llm = buat_layanan_llm_vanna(**konfigurasi_llm(ai_config))
    llm_terukur = LlmTerukur(llm)

    DIR_HASIL.mkdir(parents=True, exist_ok=True)
    registry = VerifierRegistry()
    conv_tool = None
    if allow_conversation or tenant_pool is not None:
        conv_tool = build_conversation_tool(conversation_records, rekam, eksekusi,
                                    previous_result=previous_result, question=current_question,
                                    failure_context=(runtime_kb or {}).get('failure_context') if isinstance(runtime_kb,dict) else getattr(conversation_store,'failure_context',None),
                                    request_spec=penghubung.request_spec,
                                    conversation_store=conversation_store,
                                    effective_schema=penghubung.schema_config,
                                    kb_forbidden=penghubung.kb_forbidden,select_result=select_answer_result,
                                    definisi=(definisi_untuk_klarifikasi(runtime_kb, current_question or intent_question or '')
                                              if isinstance(runtime_kb,list) else ''),
                                    selection_only=not allow_conversation,
                                    # Deskripsi ringkas (routing_in_system=True) DIMATIKAN:
                                    # audit 15112 (Bynara/DeepSeek) — model berhenti memakai
                                    # respond_to_conversation dan berputar di kb_domain_rules
                                    # sampai batas langkah. Hemat ~1,7 rb token tidak sepadan.
                                    # Instruksi routing tetap penuh di deskripsi tool.
                                    routing_in_system=False,
                                    # Hanya definisi admin dan bukti kegagalan (berganti per
                                    # pertanyaan) yang pindah ke bagian dinamis system. Tool
                                    # ada paling depan di urutan cache, jadi deskripsi yang
                                    # berganti per domain membuat seluruh cache tak terbaca
                                    # (PROGRES 3fb). Isi instruksi sama, hanya letaknya.
                                    definisi_di_system=True)
        registry.register_local_tool(conv_tool, ["user"])
        if allow_conversation:
            from app.services.anomali_tool import buat_tool_anomali
            registry.register_local_tool(buat_tool_anomali(eksekusi, catatan_anomali), ["user"])
    class RunnerPoolAman(PostgresRunner):
        """Eksekutor Agent pada pool tenant yang sama dengan aplikasi."""

        def __init__(self, pool):
            self.tenant_pool = pool

        async def run_sql(self, args, context):
            return await _run_sql_pool_aman(
                self, args, context,
                SimpleNamespace(
                    eksekusi=eksekusi, intent_question=intent_question, penghubung=penghubung, rekam=rekam,
                    timing=timing))

    class RunSqlToolChat(RunSqlTool):
        """Pakai SQL tool resmi, tanpa arahan file/visualisasi yang tak tersedia."""

        def get_args_schema(self):
            return ContextualRunSqlArgs

        async def execute(self, context, args):
            return await _jalankan_run_sql_chat(
                self, context, args,
                SimpleNamespace(
                    _super=super(), ToolResult=ToolResult, eksekusi=eksekusi, intent_question=intent_question,
                    penghubung=penghubung, rekam=rekam, result_catalog=result_catalog,
                    select_current_result=select_current_result, timing=timing))

    sql_tool_chat = RunSqlToolChat(
            sql_runner=(RunnerPoolAman(tenant_pool) if tenant_pool is not None else
                        RunnerAman(**cfg_db, options=OPSI_GATE6, connect_timeout=10)),
            file_system=_FilesystemHasilSqlSementara(),
            custom_tool_description=(
                "Jalankan SQL baca-saja dengan dialek sumber aktif yang akan melewati verifier sebelum "
                "dieksekusi. Hasil tersedia sebagai pratinjau query; gunakan hasil "
                "tersebut untuk menjawab kebutuhan pengguna."
                +RESULT_SELECTION_INSTRUCTION
            ),
        )
    registry.register_local_tool(sql_tool_chat, [])
    if katalog_tanya.aktif(katalog_runtime):registry.register_local_tool(katalog_tanya.buat_tool(katalog_runtime), [])
    if allow_conversation and previous_result:
        for tool in build_previous_result_tools(
                previous_result, current_question, conversation_records, rekam, eksekusi, sql_tool_chat,
                answer_checks_enabled=penghubung.answer_checks_enabled):
            registry.register_local_tool(tool, ["user"])

    enhancer = None
    if PAKAI_KB:
        enhancer = configure_kb_context(registry,catatan_kb,kb_tool_enabled=kb_tool_enabled,runtime_kb=runtime_kb)

    NARRATIVE_EVIDENCE_INSTRUCTION = """
ATURAN MENULIS RINGKASAN BERBASIS BUKTI:
- Pakai hanya angka, tahun, dan tanggal yang muncul pada hasil query atau pada konteks bukti; jangan menambah tanggal "hari ini", persentase, atau periode lain yang tidak ada di sana.
- Bila membandingkan dengan hasil putaran sebelumnya, sebut periode pembandingnya dan arahkan kata naik/turun sesuai selisih angka yang benar-benar ada.
- Jangan menyatakan periode lengkap atau tidak lengkap (mis. "tahun berjalan", "baru sampai tanggal X") kecuali hasil query memang menunjukkan batas tanggal tersebut.
"""

    if allow_conversation or conversation_store is not None or role_scope_schema is not None:
        from vanna.core.enhancer import LlmContextEnhancer
        kb_enhancer = enhancer

        class ConversationEnhancer(LlmContextEnhancer):
            async def enhance_system_prompt(self, system_prompt, user_message, user):
                # Susunan stabil-dulu: bagian yang sama antar-pertanyaan di depan,
                # bagian per pertanyaan setelah PENANDA_KONTEKS_DINAMIS, agar
                # prefix dapat di-cache provider (Anthropic eksplisit, sebagian
                # provider OpenAI-compatible otomatis). Isinya tidak berubah.
                return await _perkaya_prompt_sistem(
                    self, system_prompt, user_message, user,
                    SimpleNamespace(
                        CONVERSATION_ROUTING_INSTRUCTION=CONVERSATION_ROUTING_INSTRUCTION,
                        NARRATIVE_EVIDENCE_INSTRUCTION=NARRATIVE_EVIDENCE_INSTRUCTION,
                        NATIVE_INTERPRETATION_INSTRUCTION=NATIVE_INTERPRETATION_INSTRUCTION,
                        allow_conversation=allow_conversation, conv_tool=conv_tool,
                        conversation_store=conversation_store, kb_enhancer=kb_enhancer, penghubung=penghubung,
                        role_scope_schema=role_scope_schema))

            async def enhance_user_messages(self, messages, user):
                if kb_enhancer is not None:
                    return await kb_enhancer.enhance_user_messages(messages, user)
                return messages

        enhancer = ConversationEnhancer()

    from app.services.vanna_diagnostics import agent_observer
    agent = Agent(
        observability_provider=agent_observer(timing),
        llm_service=llm_terukur,
        tool_registry=registry,
        user_resolver=ResolverSederhana(),
        agent_memory=DemoAgentMemory(),
        conversation_store=conversation_store,
        conversation_filters=([BudgetedConversationFilter()]
                              if conversation_store is not None else []),
        llm_context_enhancer=enhancer,
        config=AgentConfig(
            stream_responses=False,
            # Batas langkah menyesuaikan kerumitan: 6 untuk pertanyaan
            # tunggal (angka yang sudah terbukti cukup pada log nyata), 8 bila
            # permintaan menyentuh beberapa domain sekaligus.
            max_tool_iterations=int(os.getenv(
                "POC_MAX_ITER", "8" if len((request_spec or {}).get('domains') or {}) > 1 else "6")),
            temperature=float((ai_config or {}).get("temperature")
                              if (ai_config or {}).get("temperature") is not None else temperatur_demo()),
        ),
    )
    return agent


def buat_request_context(idx: int, request_id: str, principal: dict | None = None):
    from vanna.core.user.request_context import RequestContext

    return RequestContext(
        remote_addr="127.0.0.1",
        metadata={"poc": "M10", "no": idx, "request_id": request_id,
                  "principal": principal or {}},
    )


@schema_dialect
async def jalankan_satu(
    cfg_db: dict, pertanyaan: str, idx: int, schema_config: dict, *,
    tenant_pool=None, ai_config: dict | None = None, principal: dict | None = None,
    kb_forbidden=None, kb_tool_enabled: bool = True,
    sql_contract: str | None = None,
    intent_question: str | None = None,
    allow_implicit_report_monthly: bool = True,
    skip_final_after_verified_sql: bool = False,
    allow_conversation: bool = False,
    previous_result: dict | None = None, current_question: str = "",
    runtime_kb: list[dict] | None = None,
    request_spec: dict | None = None,
    role_scope_schema: dict | None = None,
    timeout_seconds: float | None = None,
    answer_checks_enabled: bool = True,
    conversation_store=None, sdk_conversation_id: str | None = None,
    katalog_runtime: dict | None = None,
) -> dict:
    """Satu pertanyaan = satu Agent baru (paritas proses-per-pertanyaan)."""
    if tenant_pool is not None and not PAKAI_VERIFIER:
        raise RuntimeError("Pengaman SQL platform harus aktif. Gunakan answer_checks_enabled untuk diagnosis makna jawaban.")
    rekam: list[dict] = []
    eksekusi: list[dict] = []
    catatan_kb: list[dict] = []
    conversation_records: list[dict] = []
    catatan_anomali: list[dict] = []
    request_id = uuid.uuid4().hex
    file_user = hashlib.sha256(f"poc-vanna-{request_id}".encode()).hexdigest()[:16]
    shape_question = intent_question or pertanyaan
    penghubung = PenghubungVerifier(cfg_db, schema_config,
                                    kb_forbidden=kb_forbidden,
                                    tenant_pool=tenant_pool,
                                    sql_contract=sql_contract,
                                    result_shape_question=shape_question,
                                    allow_implicit_report_monthly=(
                                        allow_implicit_report_monthly), request_spec=request_spec,
                                    answer_checks_enabled=answer_checks_enabled,
                                    role_scope_schema=role_scope_schema,
                                    kebijakan_status=_kebijakan_status_katalog(katalog_runtime), kebijakan_tgl=kebijakan_tanggal.dari_katalog(katalog_runtime))
    batas_iterasi = int(os.getenv(
        "POC_MAX_ITER", "8" if len((request_spec or {}).get('domains') or {}) > 1 else "6"))
    timing = {
        "llm_ms": 0.0, "llm_calls": 0,
        "llm_per_call_ms": [],
        "llm_prompt_tokens": 0, "llm_completion_tokens": 0,
        "llm_total_tokens": 0, "llm_per_call_usage": [],
        "llm_bypassed_calls": 0,
        "final_synthesis_bypassed": 0,
        "jawaban_deterministik": False,
        "verifier_ms": 0.0, "verifier_calls": 0,
        "verifier_offline_ms": 0.0, "verifier_acquire_ms": 0.0,
        "verifier_explain_ms": 0.0,
        "sql_ms": 0.0, "sql_calls": 0,
    }
    agent = bangun_agent(cfg_db, rekam, eksekusi, catatan_kb, penghubung, timing,
                         tenant_pool=tenant_pool, ai_config=ai_config,
                         principal=principal, kb_tool_enabled=kb_tool_enabled,
                          intent_question=shape_question,
                          request_spec=request_spec,
                          skip_final_after_verified_sql=skip_final_after_verified_sql,
                          allow_conversation=allow_conversation,
                          conversation_records=conversation_records, catatan_anomali=catatan_anomali,
                          previous_result=previous_result, current_question=current_question,
                          runtime_kb=runtime_kb,conversation_store=conversation_store,
                          role_scope_schema=role_scope_schema, katalog_runtime=katalog_runtime)

    teks: list[str] = []
    status = "OK"
    mulai = time.perf_counter()
    try:
        async def jalankan():
            async for komponen in agent.send_message(
                request_context=buat_request_context(idx, request_id, principal),
                message=pertanyaan if conversation_store is not None else append_result_shape_instruction(
                    pertanyaan, shape_question,
                    request_spec=request_spec,
                    allow_implicit_report_monthly=allow_implicit_report_monthly),
                conversation_id=sdk_conversation_id or f"poc-m10-q{idx}",
            ):
                isi = None
                sc = getattr(komponen, "simple_component", None)
                if sc is not None and getattr(sc, "text", None):
                    isi = sc.text
                elif getattr(komponen, "content", None):
                    isi = komponen.content
                if isi and not adalah_teks_hasil_tool(str(isi)):
                    teks.append(str(isi))

        await asyncio.wait_for(jalankan(), timeout=timeout_seconds if timeout_seconds is not None else TIMEOUT_DETIK)
        if conversation_store is not None and conversation_store.last_error:
            raise conversation_store.last_error
        if timing.get("_provider_access_denied_code"):
            from app.services.query_failure import failure
            timing['_last_failure']=timing.get('_llm_failure') or failure('provider_failure','provider','provider',sql_executed=bool(timing['sql_calls']),admin_detail={'http_status':timing['_provider_access_denied_code']})
            status = "PROVIDER_ACCESS_DENIED: HTTP " + str(
                timing["_provider_access_denied_code"])
        elif timing.get("_provider_unavailable_code"):
            from app.services.query_failure import failure
            timing['_last_failure']=timing.get('_llm_failure') or failure('provider_failure','provider','provider',sql_executed=bool(timing['sql_calls']),admin_detail={'http_status':timing['_provider_unavailable_code']})
            status = "PROVIDER_UNAVAILABLE: HTTP " + str(
                timing["_provider_unavailable_code"])
        elif timing.get('_llm_failure'):
            timing['_last_failure'] = timing['_llm_failure']
            status = 'ERROR: LLM call failed'
        elif timing.get('_agent_exception_type'):
            from app.services.query_failure import failure
            timing['_last_failure'] = failure('generation_failure','agent','vanna',
                sql_executed=bool(timing['sql_calls']),
                admin_detail={'exception_type':timing['_agent_exception_type']})
            status = 'ERROR: Agent failed'
        elif not eksekusi and not conversation_records and (timing.get('llm_call_trace') or [{}])[-1].get('outcome') == 'empty':
            from app.services.query_failure import failure
            timing['_last_failure'] = failure('generation_failure','generation','vanna',
                sql_executed=False,admin_detail={'reason':'empty_response'})
            status = 'ERROR: Empty LLM response'
    except asyncio.TimeoutError:
        from app.services.query_failure import failure
        timing['_last_failure']=failure('request_timeout','agent','vanna',sql_executed=bool(timing['sql_calls']),cancelled=True)
        status = f"TIMEOUT >{timeout_seconds if timeout_seconds is not None else TIMEOUT_DETIK}s"
    except Exception as e:
        status = f"ERROR: {type(e).__name__}: {str(e)[:200]}"
        kode_provider = kode_error_provider_transien(e)
        from app.services.query_failure import failure
        timing['_last_failure']=failure('provider_failure' if kode_provider is not None or kode_error_provider_akses(e) is not None else 'generation_failure',
            'provider' if kode_provider is not None or kode_error_provider_akses(e) is not None else 'agent','vanna',
            sql_executed=bool(timing['sql_calls']),admin_detail={'exception_type':type(e).__name__})
        if kode_provider is not None:
            status = f"PROVIDER_UNAVAILABLE: HTTP {kode_provider}"
        else:
            kode_akses_provider = kode_error_provider_akses(e)
            if kode_akses_provider is not None:
                status = f"PROVIDER_ACCESS_DENIED: HTTP {kode_akses_provider}"
    finally:
        try:
            await penghubung.tutup()
        finally:
            bersihkan_hasil_query_vanna(DIR_HASIL / file_user)
    if conversation_store is not None and conversation_store.last_error:
        raise conversation_store.last_error
    durasi = time.perf_counter() - mulai
    total_ms = round(durasi * 1000, 1)
    timing["lainnya_ms"] = round(
        max(0.0, total_ms - timing["llm_ms"] - timing["verifier_ms"] - timing["sql_ms"]), 1
    )
    timing["total_ms"] = total_ms

    ditolak = [r for r in rekam if r.get("ok") is False]
    lolos = [r for r in rekam if r.get("ok") is True]
    gate: dict[str, int] = {}
    for r in ditolak:
        gate[r["gate"]] = gate.get(r["gate"], 0) + 1

    from app.services.agent_results import select_current_result,result_catalog,supporting_result_evidence,selected_blocks
    from app.services.previous_result_context import can_explain_previous,can_explain_verified_diagnosis
    valid_explanation = bool(conversation_records
        and conversation_records[-1]['kind'] == 'result_explanation'
        and (can_explain_previous(rekam,eksekusi) or can_explain_verified_diagnosis(rekam,eksekusi)))
    has_result_ids=any(e.get('result_id') for e in eksekusi)
    selected=select_current_result(rekam,eksekusi) if has_result_ids else None
    sql_final = (pilih_sql_final_dieksekusi(eksekusi) if valid_explanation else
                 pilih_sql_final_dieksekusi(eksekusi,rekam))
    tabel = tabel_dari_sql(sql_final) if sql_final else []
    meta = [r for r in rekam if r.get("meta")]
    hasil_final = selected
    if not has_result_ids or valid_explanation:
        hasil_final=next((e for e in reversed(eksekusi)
                          if e['sql'].strip()==(sql_final or '').strip()),None)
    if hasil_final and not valid_explanation and isinstance(hasil_final.get('request_context'),dict):
        snapshot=deepcopy(hasil_final['request_context'])
        if penghubung.request_spec is None:penghubung.request_spec={}
        penghubung.request_spec.clear();penghubung.request_spec.update(snapshot)
        if conversation_store is not None:
            await conversation_store.patch_state({'active_request':penghubung.request_spec})
    final_query_verified = bool(
        hasil_final
        and any(
            catatan.get("ok")
            and (not has_result_ids or catatan.get('attempt_id')==hasil_final.get('attempt_id'))
            and catatan.get("sql_final_verifier") == sql_final
            for catatan in rekam
        )
    )
    if not final_query_verified and hasil_final and sql_final:
        # Sebagian model mengulang kandidat yang sudah lolos tanpa mengirim
        # ulang tool pemilihan hasil. Hasil untuk SQL final yang sudah
        # diverifikasi tetap sah, jadi jawabannya tidak perlu digagalkan.
        final_query_verified = any(
            catatan.get("ok") is True
            and catatan.get("sql") == sql_final
            and (not has_result_ids or catatan.get('attempt_id') == hasil_final.get('attempt_id'))
            for catatan in rekam
        )
    status, batas_iterasi_tercapai, jawaban_teks = finalisasi_status_dan_jawaban(
        status, teks, ditolak, eksekusi, batas_iterasi,
        final_query_verified=final_query_verified,
        final_result_summary=ringkasan_hasil_final(timing,rekam,eksekusi),
    )
    if has_result_ids and not selected and not valid_explanation and status in {'OK','PARTIAL','DITOLAK'}:
        from app.services.query_failure import failure,public_failure
        timing['_last_failure']=failure('generation_failure','answer_selection','vanna',
            sql_executed=True,cause='answer_result_not_selected')
        status='ERROR: Answer result not selected'
        jawaban_teks=public_failure(timing['_last_failure'])['safe_reason']
    # Sebagian model menjalankan ulang kandidat yang sudah lolos tanpa memilih
    # hasil. Selama hasil untuk SQL final yang tervalidasi ada, jawaban tetap
    # disajikan dan tidak digagalkan.
    if (status.startswith('ERROR: Answer result not selected') and not selected
            and final_query_verified and hasil_final
            and int(hasil_final.get('n_baris') or 0) > 0):
        status='OK'
        jawaban_teks=("Query final lolos verifier dan berhasil dijalankan. "
                      "Lihat tabel untuk rincian hasil.")
    # Kehabisan langkah bukan alasan membuang hasil yang sudah tervalidasi.
    # Sebagian pertanyaan butuh satu-dua langkah lebih; lebih jujur menyajikan
    # tabel yang ada dengan tanda "belum lengkap" daripada pesan galat kosong.
    if (batas_iterasi_tercapai and final_query_verified and hasil_final
            and status not in {'OK','PARTIAL'}):
        from app.services.query_failure import failure,public_failure
        timing['_last_failure']=failure('partial_result','agent_steps','vanna',
            sql_executed=True,cause='step_limit_reached')
        status='PARTIAL'
        jawaban_teks=public_failure(timing['_last_failure'])['safe_reason']
    # Supporting run_sql yang ditolak gate intent (menyimpang dari kontrak
    # jawaban, misalnya dasar tanggal lain yang tidak diminta) tidak pernah
    # dieksekusi dan bukan bagian permintaan pengguna. Penolakannya tetap
    # tercatat di sql_attempts, tetapi tidak menurunkan jawaban utama yang
    # sudah terverifikasi menjadi parsial. Gate teknis (explain, eksekusi,
    # result_completeness, dan lainnya) tetap dihitung sebagai kegagalan.
    def _pendukung_gagal(r):
        if r.get('ok') is not False or r.get('result_role')!='supporting':return False
        return not (r.get('tool')=='run_sql' and r.get('gate')=='intent' and final_query_verified)
    if selected and status=='OK' and any(_pendukung_gagal(r) for r in rekam):
        from app.services.query_failure import failure,public_failure
        timing['_last_failure']=failure('partial_result','supporting_query','vanna',sql_executed=True,
            cause='supporting_query_failed')
        status='PARTIAL'
        jawaban_teks=public_failure(timing['_last_failure'])['safe_reason']
    if valid_explanation and status in {"OK", "DITOLAK", "PARTIAL"}:
        status = "OK"
        jawaban_teks = conversation_records[-1]["message"]
    valid_clarification = bool(conversation_records
        and conversation_records[-1]["kind"] == "clarification"
        and not eksekusi and all(r.get("gate") == "ambiguity" for r in rekam))
    if valid_clarification and status in {"OK", "DITOLAK", "PARTIAL"}:
        status = "OK"
        jawaban_teks = conversation_records[-1]["message"]
    argument_errors=[r for r in timing.get('tool_rejections',[]) if r.get('kind')=='arguments']
    if (argument_errors and not eksekusi and not rekam and not conversation_records
            and not timing.get('_last_failure') and status in {'OK','PARTIAL','DITOLAK'}):
        from app.services.query_failure import failure,public_failure
        timing['_last_failure']=failure('generation_failure','tool_arguments','tool_protocol',
            sql_executed=False,cause='invalid_tool_arguments',admin_detail={'argument_errors':[
                {'tool':r['tool'],'error':r.get('argument_error',{'code':'schema_validation'})} for r in argument_errors]})
        status='ERROR: Invalid tool arguments'
        jawaban_teks=public_failure(timing['_last_failure'])['safe_reason']
    jawaban_deterministik = timing.pop("_jawaban_deterministik", None)
    # Hilangkan pesan tool mentah (CSV/path file) dari ringkasan user.
    jawaban_teks = pilih_ringkasan_final(
        status, ditolak, jawaban_teks, jawaban_deterministik
    )

    if timing.get('_terminal_sql_failure'):
        # Earlier metadata/diagnostic results cannot become the successful
        # answer to an operation whose native execution failed.
        from app.services.query_failure import public_failure,failure,failure_explanation_message
        terminal=timing['_terminal_sql_failure']
        failed=next((r for r in reversed(rekam) if r.get('ok') is False),{})
        if (selected and final_query_verified and failed.get('result_role')=='supporting'
                and terminal.get('cleanup_completed') is True and terminal.get('code')!='cleanup_failed'):
            timing['_last_failure']=failure('partial_result','supporting_query','vanna',sql_executed=True,
                cause='supporting_query_failed',parts=[{'id':'supporting','title':'Pemeriksaan tambahan','failure':terminal}])
            status='PARTIAL'
            jawaban_teks=failure_explanation_message(timing['_last_failure'])
        else:
            timing['_last_failure']=terminal
            status='ERROR: SQL operation failed'
            jawaban_teks=public_failure(terminal)['safe_reason']
            sql_final=None
            tabel=[]
            hasil_final=None
    cuplikan = (hasil_final or {}).get("cuplikan", [])
    sql_export = None
    if hasil_final:
        for catatan in reversed(rekam):
            if catatan.get("sql_final_verifier") == sql_final and catatan.get("ok") and (
                    not has_result_ids or catatan.get('attempt_id')==hasil_final.get('attempt_id')):
                sql_export = catatan.get("sql")
                break

    from app.services.answer_completion import current_result_after_provider_failure
    answer_completion=(current_result_after_provider_failure(timing.get('_last_failure'),rekam,eksekusi)
                       if hasil_final and final_query_verified and not timing.get('_terminal_sql_failure') else None)
    injeksi_enhancer = [c for c in catatan_kb if c["sumber"] == "enhancer"]
    hasil = {
        "no": idx,
        "pertanyaan": pertanyaan,
        "status": status,
        **({'answer_completion':answer_completion} if answer_completion else {}),
        'failure':timing.get('_last_failure') if status not in {'OK'} else None,
        "provider_unavailable": status.startswith("PROVIDER_UNAVAILABLE:"),
        "provider_access_denied": status.startswith("PROVIDER_ACCESS_DENIED:"),
        "provider_status_code": (
            int(status.rsplit(" ", 1)[-1])
            if status.startswith(("PROVIDER_UNAVAILABLE:", "PROVIDER_ACCESS_DENIED:")) else None
        ),
        "durasi_s": round(durasi, 2),
        "durasi_tahap": {k: v for k, v in timing.items() if k != "_daftar_alat"},  # objek skema tool (jalur_katalog)
        "data_target": os.getenv("POC_DATA_TARGET", "clone"),
        "kb_aktif": PAKAI_KB,
        "kb_item_diinjeksi": injeksi_enhancer[0]["jumlah_item"] if injeksi_enhancer else 0,
        "kb_panjang_prompt": injeksi_enhancer[0]["panjang_teks"] if injeksi_enhancer else 0,
        "kb_ids": injeksi_enhancer[0]["ids"] if injeksi_enhancer else [],
        "kb_source": "runtime_tenant_kb" if runtime_kb is not None else "kosong",
        "kb_delivery": [{key: record[key] for key in ('sumber', 'panjang_teks', 'delivery') if key in record}
                        for record in catatan_kb if isinstance(record.get('delivery'), dict)],
        "kb_tool_dipanggil_llm": any(c["sumber"] == "tool" for c in catatan_kb),
        "conversation_response": (conversation_records[-1] if conversation_records else None),
        "verifier_aktif": PAKAI_VERIFIER,
        "answer_checks_enabled": answer_checks_enabled,
        "jumlah_sql_dicek_verifier": len(rekam),
        "jumlah_lolos_verifier": len(lolos),
        "jumlah_ditolak_verifier": len(ditolak),
        "gate_penolakan": gate,
        "sql_ditolak": [
            {"sql": r["sql"], "gate": r["gate"], "reason": r["reason"],
             "role_scope_rejection": bool(r.get("role_scope_rejection")),
             'failure':r.get('failure'),
             'sql_final_verifier':r.get('sql_final_verifier'),
             "meta": r.get("meta", False)}
            for r in ditolak
        ],
        "verdict_per_sql": [
            {"sql": r["sql"], "meta": r.get("meta", False), "ok": r.get("ok"),
             'attempt_id':r.get('attempt_id'),'result_role':r.get('result_role'),
             'request_context':r.get('request_context'),
             'sql_final_verifier':r.get('sql_final_verifier'),
             "gate": r.get("gate"), "reason": r.get("reason"),
             'failure':r.get('failure'),'duplicate_rejection':r.get('duplicate_rejection',False),
             "explain": r.get("explain")}
            for r in rekam
        ],
        "jumlah_tool_call": len(rekam),
        "jumlah_query_meta": len(meta),
        "pakai_information_schema": bool(meta),
        "sql_final": sql_final,
        'selected_result_id':(hasil_final or {}).get('result_id'),
        'blok_hasil':(selected_blocks(eksekusi,selected) if selected and not valid_explanation else []),
        'temuan_anomali':catatan_anomali if selected and not valid_explanation else [],
        'dugaan':((selected.get('dugaan') or []) if selected and selected.get('selection_execution_count')==len(eksekusi)
            and not valid_explanation else []),
        'result_catalog':result_catalog(eksekusi),
        'supporting_results':supporting_result_evidence(rekam,eksekusi) if selected else [],
        'supporting_answers':(selected.get('supporting_answers',[]) if selected
            and selected.get('selection_attempt_count')==len(rekam)
            and selected.get('selection_execution_count')==len(eksekusi) else []),
        "request_context": penghubung.request_spec,
        "tabel_final": tabel,
        "filter_batal": bool(sql_final and RE_BATAL.search(sql_final)),
        "filter_retur": bool(sql_final and RE_RETUR.search(sql_final)),
        "pakai_totalestimasibiaya": bool(sql_final and "totalestimasibiaya" in sql_final.lower()),
        "semua_sql": [r["sql"] for r in rekam],
        "jumlah_sql_dieksekusi": len(eksekusi),
        "sql_final_n_baris": (hasil_final or {}).get("n_baris"),
        "sql_final_kolom": (hasil_final or {}).get("kolom", []),
        "sql_final_cuplikan": cuplikan,
        "sql_final_baris": (hasil_final or {}).get("baris", cuplikan),
        "sql_export": sql_export,
        "panjang_jawaban_char": len(jawaban_teks),
        "batas_iterasi_tercapai": batas_iterasi_tercapai,
        "max_tool_iterations": batas_iterasi,
        "jawaban_teks": jawaban_teks,
        "result_explanation": (
            conversation_records[-1] if conversation_records
            and conversation_records[-1]["kind"] == "result_explanation"
            and valid_explanation else None),
        "conversation_kind": (
            conversation_records[-1]["kind"]
            if allow_conversation and status == "OK" and conversation_records
            and not eksekusi and (not rekam or valid_clarification) else None
        ),
    }
    return hasil


