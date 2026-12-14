"""Tahap akhir satu giliran agen: status, hasil final, dan keluaran `jalankan_satu`.

Dipisah dari `vanna_agen.jalankan_satu` (12 Des 2026) tanpa mengubah isi; hanya mengolah catatan rekam/eksekusi
yang dikumpulkan agen, tanpa memanggil model atau database.
"""
from __future__ import annotations

from dataclasses import dataclass
from app.services.database_source import current_dialect
import os
import re
from copy import deepcopy
from app.services.agen.jawaban_agen import finalisasi_status_dan_jawaban, pilih_ringkasan_final, kode_error_provider_akses, kode_error_provider_transien


RE_META = re.compile(
    r"\b(information_schema|pg_catalog|pg_class|pg_attribute|pg_namespace|"
    r"pg_tables|pg_views|pg_proc|pg_type|pg_indexes|pg_stat\w*)\b",
    re.I,
)


RE_BATAL = re.compile(r"\bbatal\b", re.I)


RE_RETUR = re.compile(r"\bretur\b", re.I)


# ---------------------------------------------------------------------------
# Utilitas analisis SQL
# ---------------------------------------------------------------------------
def query_meta(sql: str) -> bool:
    return bool(RE_META.search(sql or ""))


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


def status_sesudah_agen(status: str, timing: dict, eksekusi: list, conversation_records: list) -> str:
    """Status giliran dari catatan provider/agen setelah agen selesai tanpa pengecualian."""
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
    return status


def status_dari_galat(e: Exception, timing: dict) -> str:
    """Status giliran dari pengecualian agen; mencatat kegagalan di timing['_last_failure']."""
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
    return status


@dataclass
class PilihanHasil:
    """Hasil yang menjadi jawaban giliran ini beserta bukti verifikasinya."""
    valid_explanation: bool
    has_result_ids: bool
    selected: dict | None
    sql_final: str | None
    tabel: list
    meta: list
    hasil_final: dict | None
    final_query_verified: bool


async def pilih_hasil_final(rekam: list, eksekusi: list, conversation_records: list, penghubung,
                            conversation_store) -> PilihanHasil:
    from app.services.agent_results import select_current_result,result_catalog,supporting_result_evidence,selected_blocks
    from app.services.previous_result_context import can_explain_previous,can_explain_verified_diagnosis
    valid_explanation = bool(conversation_records
        and conversation_records[-1]['kind'] == 'result_explanation'
        and (can_explain_previous(rekam,eksekusi) or can_explain_verified_diagnosis(rekam,eksekusi)))
    has_result_ids=any(e.get('result_id') for e in eksekusi)
    from app.services import bagian_jawaban  # bagian yang dinyatakan model: yang terjawab tampil, sisanya ditandai
    bagian_jawaban.pilih(rekam,eksekusi,akhir=True)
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
    return PilihanHasil(valid_explanation, has_result_ids, selected, sql_final, tabel, meta, hasil_final,
                        final_query_verified)


def tentukan_status_akhir(status: str, teks: list, rekam: list, eksekusi: list, conversation_records: list,
                          timing: dict, batas_iterasi: int, p: PilihanHasil) -> tuple[str, str, bool, bool]:
    """Status dan teks jawaban akhir. Kegagalan SQL terminal mengosongkan hasil di `p`."""
    ditolak = [r for r in rekam if r.get("ok") is False]
    valid_explanation, has_result_ids, selected = p.valid_explanation, p.has_result_ids, p.selected
    sql_final, tabel, meta, hasil_final = p.sql_final, p.tabel, p.meta, p.hasil_final
    final_query_verified = p.final_query_verified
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
    p.sql_final, p.tabel, p.hasil_final = sql_final, tabel, hasil_final
    return status, jawaban_teks, batas_iterasi_tercapai, valid_clarification


def susun_hasil(*, idx: int, pertanyaan: str, status: str, jawaban_teks: str, durasi: float, timing: dict,
                rekam: list, eksekusi: list, catatan_kb: list, conversation_records: list, catatan_anomali: list,
                penghubung, p: PilihanHasil, batas_iterasi: int, batas_iterasi_tercapai: bool,
                valid_clarification: bool, allow_conversation: bool, runtime_kb, answer_checks_enabled: bool,
                pakai_kb: bool, pakai_verifier: bool) -> dict:
    """Keluaran jalankan_satu untuk mesin chat, audit, dan eval."""
    PAKAI_KB, PAKAI_VERIFIER = pakai_kb, pakai_verifier
    from app.services.agent_results import result_catalog, supporting_result_evidence, selected_blocks
    from app.services import bagian_jawaban
    ditolak = [r for r in rekam if r.get("ok") is False]
    lolos = [r for r in rekam if r.get("ok") is True]
    gate: dict[str, int] = {}
    for r in ditolak:
        gate[r["gate"]] = gate.get(r["gate"], 0) + 1
    valid_explanation, has_result_ids, selected = p.valid_explanation, p.has_result_ids, p.selected
    sql_final, tabel, meta, hasil_final = p.sql_final, p.tabel, p.meta, p.hasil_final
    final_query_verified = p.final_query_verified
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
        'rencana_bagian':bagian_jawaban.rencana(rekam),
        'catatan_bagian':bagian_jawaban.catatan(rekam,eksekusi) if selected and not valid_explanation else '',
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
