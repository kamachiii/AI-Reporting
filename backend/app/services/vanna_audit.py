"""Ringkasan audit dan bukti kegagalan Vanna: alasan verifier, waktu tahap, percobaan SQL, kegagalan tab."""
from __future__ import annotations

import json
import re
from app.services.galat_domain import AIConfigError
from app.services.conversation_intent import VannaOutputError
from app.services.sql_guard import SqlGuardError


def _pesan_dimensi_data_tidak_tersedia(dimensions: list[str]) -> str:
    """Jelaskan hasil grouping kosong tanpa menyamarkannya sebagai anggota."""
    labels = {
        "customer": "pelanggan", "service_advisor": "service advisor",
        "model": "model", "mekanik": "mekanik", "salesman": "salesman",
        "dealer": "dealer", "sparepart": "suku cadang", "month": "bulan",
        "day": "hari", "week": "minggu", "year": "tahun",
        "quarter": "kuartal", "semester": "semester",
    }
    names = [labels.get(name, name.replace("_", " ")) for name in dimensions]
    daftar = ", ".join(names)
    return (
        f"Rincian per {daftar} belum tersedia karena nilai dimensi pada data "
        "cabang kosong atau belum dipetakan. Kelompok kosong tidak ditampilkan "
        "seolah-olah merupakan anggota yang valid."
    )


def _ringkas_alasan_penolakan_verifier(sql_ditolak: list[dict]) -> list[str]:
    """Log kelas penyebab penolakan tanpa merekam SQL atau literal query."""
    ringkasan = set()
    for item in sql_ditolak or []:
        gate = str(item.get("gate") or "lainnya")
        reason = str(item.get("reason") or "")
        if gate == "budget":
            detail = re.match(
                r"(depth|kedalaman AST|jumlah join|jumlah CTE|jumlah UNION) (\d+)",
                reason,
            )
            if detail:
                nama = {"depth": "depth", "kedalaman AST": "depth",
                        "jumlah join": "joins", "jumlah CTE": "ctes",
                        "jumlah UNION": "unions"}[detail.group(1)]
                ringkasan.add(f"{gate}:{nama} {detail.group(2)}")
            else:
                ringkasan.add(f"{gate}:kompleksitas")
        elif gate == "profil":
            node = re.search(
                r"konstruksi di luar profil \(v\d+\):\s*([A-Za-z0-9_]+)",
                reason,
            )
            fungsi = re.search(
                r"fungsi di luar profil \(v\d+\):\s*([A-Za-z0-9_]+)",
                reason,
            )
            detail = (node or fungsi)
            ringkasan.add(f"{gate}:{detail.group(1) if detail else 'aturan profil'}")
        elif gate == "whitelist":
            objek = re.search(
                r"(?:tabel|kolom) '([A-Za-z_][A-Za-z0-9_$]*(?:\.[A-Za-z_][A-Za-z0-9_$]*)?)'",
                reason,
            )
            jenis = "tabel" if "tabel" in reason.lower() else "kolom"
            ringkasan.add(f"{gate}:{jenis}:{objek.group(1) if objek else 'tidak tersedia'}")
        elif gate == "intent":
            lower_reason = reason.lower()
            # Only persist canonical, known dimension names. A free-form
            # dimension phrase can contain user data, so unknown values stay
            # in the generic category instead of being copied into the audit.
            dimension_aliases = {
                "model": "model", "tipe": "model", "varian": "model",
                "customer": "customer", "pelanggan": "customer",
                "konsumen": "customer", "mekanik": "mechanic",
                "teknisi": "mechanic", "mechanic": "mechanic",
                "salesman": "salesman", "sales": "salesman",
                "wiraniaga": "salesman", "dealer": "dealer",
                "cabang": "dealer", "sparepart": "sparepart",
                "part": "sparepart", "suku_cadang": "sparepart",
                "service_advisor": "service_advisor", "nama_sa": "service_advisor",
                "month": "month", "bulan": "month", "monthly": "month",
                "day": "day", "hari": "day", "week": "week",
                "minggu": "week", "year": "year", "tahun": "year",
                "quarter": "quarter", "kuartal": "quarter",
                "triwulan": "quarter", "semester": "semester",
            }
            match_dimension = re.search(
                r"\bdimensi\s+['\"]?([a-z_]+)", lower_reason)
            canonical_dimension = (dimension_aliases.get(match_dimension.group(1))
                                   if match_dimension else None)
            flag_valid = re.search(
                r"transaksi valid harus mengecualikan\s+[a-z_]+\.(batal|retur)\b", lower_reason)
            if "ukuran ranking tidak sesuai" in lower_reason:
                ringkasan.add("intent:ranking_measure_mismatch")
            elif "ranking" in lower_reason and "belum diterapkan" in lower_reason:
                ringkasan.add("intent:ranking_limit_not_applied")
            elif flag_valid:
                ringkasan.add(f"intent:valid_transaction_filter:{flag_valid.group(1)}")
            elif "transaksi valid harus mengecualikan" in lower_reason:
                ringkasan.add("intent:valid_transaction_filter")
            elif "pembelian memakai dasar tanggal" in lower_reason:
                ringkasan.add("intent:purchase_date_basis")
            elif "nama master" in lower_reason and "model" in lower_reason:
                ringkasan.add("intent:model_master_name")
            elif "nama dari detail transaksi" in lower_reason:
                ringkasan.add("intent:mechanic_name_variants")
            elif "kode mekanik yang unik" in lower_reason:
                ringkasan.add("intent:mechanic_identity_key")
            elif "mengembalikan dimensi" in lower_reason:
                if canonical_dimension:
                    ringkasan.add(f"intent:missing_dimension:{canonical_dimension}")
                else:
                    ringkasan.add("intent:requested_dimension_missing")
            elif "mengelompokkan metrik" in lower_reason:
                if canonical_dimension:
                    ringkasan.add(
                        f"intent:dimension_not_grouped:{canonical_dimension}")
                else:
                    ringkasan.add("intent:requested_dimension_not_grouped")
            elif "dikelompokkan" in lower_reason and re.search(
                    r"\b(?:bulan|month|monthly)\b", lower_reason):
                ringkasan.add("intent:dimension_not_grouped:month")
            elif "harus mengembalikan dimensi" in lower_reason:
                if canonical_dimension:
                    ringkasan.add(f"intent:missing_dimension:{canonical_dimension}")
                else:
                    ringkasan.add("intent:requested_dimension_missing")
            elif "tahun" in lower_reason or "periode" in lower_reason:
                year = re.search(r"\b20\d{2}\b", lower_reason)
                if year and "tahun" in lower_reason:
                    ringkasan.add(f"intent:missing_year:{year.group(0)}")
                else:
                    ringkasan.add("intent:requested_period_missing")
            elif "bulan" in lower_reason or "rincian waktu" in lower_reason:
                ringkasan.add("intent:requested_time_grain")
            elif "baris record" in lower_reason:
                ringkasan.add("intent:record_rows_required")
            else:
                ringkasan.add("intent:kontrak domain")
        elif gate == "eksekusi":
            ringkasan.add(gate)
        elif gate in {"bentuk", "explain"}:
            ringkasan.add(f"{gate}:aturan query")
        else:
            ringkasan.add(gate)
    return sorted(ringkasan)


def _jejak_verifier_aman(hasil: dict) -> dict:
    """Metadata audit per SQL tanpa menyimpan SQL, literal, atau error mentah."""
    diperiksa = int(hasil.get("jumlah_sql_dicek_verifier") or 0)
    ditolak = hasil.get("sql_ditolak") or []
    return {
        "checked": diperiksa,
        "passed": int(hasil.get("jumlah_lolos_verifier") or 0),
        "rejected": int(hasil.get("jumlah_ditolak_verifier") or len(ditolak)),
        "reasons": _ringkas_alasan_penolakan_verifier(ditolak),
    }


def _percobaan_sql_untuk_audit(hasil: dict) -> list[dict]:
    """SQL candidates and exact verifier decisions for the existing admin audit.

    Exclude provider payloads and raw database execution errors. SQL has the
    same access boundary as generated_sql, not the public verifier summary.
    """
    return [{
        "sql": str(item.get("sql") or ""),
        "ok": bool(item.get("ok")), "meta": bool(item.get("meta")),
        "gate": str(item.get("gate") or ""),
        "reason": ("eksekusi gagal" if item.get("gate") == "eksekusi"
                   else str(item.get("reason") or "")),
        'failure':item.get('failure'),'explain':item.get('explain'),
          'final_sql':item.get('sql_final_verifier'),
        'duplicate_rejection':item.get('duplicate_rejection',False),
        'attempt_id':item.get('attempt_id'),'result_role':item.get('result_role'),
        'request_context':item.get('request_context'),
        # Fase 4: SQL tulisan model sebelum rujukan dataset diperluas, dan dataset (id+versi) yang dipakai.
        **({'katalog_dipakai':item.get('katalog_dipakai')}
           if item.get('katalog_dipakai') else {}),
    } for item in (hasil.get("verdict_per_sql") or [])]


def _waktu_tahap_audit_aman(hasil: dict) -> dict:
    """Keep stage timings and call counts in audit without provider payloads."""
    from app.services.vanna_diagnostics import safe_call_evidence
    durations = hasil.get("durasi_tahap") or {}
    timing = {}
    if 'result_catalog' in hasil:
        timing['result_selection']={'selected_result_id':hasil.get('selected_result_id'),
                                    'results':hasil['result_catalog']}
    if isinstance(hasil.get('kb_delivery'), list):
        timing['kb_delivery'] = hasil['kb_delivery']
    for key in (
        "total_ms", "llm_ms", "verifier_ms", "sql_ms", "lainnya_ms", "queue_ms",
        "sql_permission_ms", "sql_data_ms", "sql_pool_acquire_ms", "sql_cleanup_ms",
        "sql_worker_queue_ms", "sql_worker_ms",
        "verifier_offline_ms", "verifier_acquire_ms", "verifier_explain_ms",
        "llm_calls", "llm_bypassed_calls", "final_synthesis_bypassed",
        "verifier_calls", "sql_calls",
        "llm_prompt_tokens", "llm_completion_tokens", "llm_total_tokens", "llm_cached_tokens",
    ):
        value = durations.get(key)
        if isinstance(value, (int, float)) and value >= 0:
            timing[key] = round(value) if key.endswith("_ms") else int(value)
    if isinstance(durations.get("llm_per_call_ms"), list):
        timing["llm_per_call_ms"] = [round(v) for v in durations["llm_per_call_ms"]
                                     if isinstance(v, (int, float)) and v >= 0]
    usage = [{k: int(v) for k, v in item.items()
              if k in {"prompt_tokens", "completion_tokens", "total_tokens", "cached_tokens"}
              and isinstance(v, (int, float)) and v >= 0}
             for item in durations.get("llm_per_call_usage", []) if isinstance(item, dict)]
    usage = [item for item in usage if item]
    if usage:
        timing["llm_per_call_usage"] = usage
        timing["token_usage_available"] = True
    if isinstance(durations.get("llm_call_trace"), list):
        timing["llm_call_trace"] = [{
            **safe_call_evidence(item),
            "index": item.get("index"), "duration_ms": item.get("duration_ms"),
            "phase": item.get("phase") if item.get("phase") in {"initial", "sql_repair", "after_tool"} else None,
            "prior_rejection_gate": item.get("prior_rejection_gate")
                if item.get("prior_rejection_gate") in {"intent", "ambiguity", "ast", "schema", "budget", "explain", "eksekusi",'bentuk','profil','whitelist','arguments','reference','infra','result_completeness'} else None,
        } for item in durations["llm_call_trace"] if isinstance(item, dict)
           and isinstance(item.get("index"), int) and isinstance(item.get("duration_ms"), (int,float))]
    if isinstance(durations.get('tool_rejections'),list):
        from app.services.tool_arguments import argument_audit, validation_audit
        timing['tool_rejections']=[{'tool':str(r.get('tool',''))[:80],
            'kind':r.get('kind') if r.get('kind') in {'arguments','tool'} else 'tool',
            'reason':str(r.get('reason',''))[:600],
            **({'argument_error':argument_audit(r['argument_error'])} if isinstance(r.get('argument_error'),dict) else {}),
            **({'validation':validation_audit(r['validation'])} if isinstance(r.get('validation'),dict) else {}),
            # Potongan teks penjelasan yang ditolak (teks model, bukan data tenant mentah), untuk diagnosis tolakan.
            **({'rejected_text':[str(t)[:300] for t in r['rejected_text'][:8]]} if isinstance(r.get('rejected_text'),list) else {})}
            for r in durations['tool_rejections'][:32] if isinstance(r,dict)]
    for kunci in ('supporting_rejections', 'supporting_dropped'):  # putaran penjelasan pendukung
        if isinstance(durations.get(kunci), int):
            timing[kunci] = durations[kunci]
    if isinstance(durations.get('tanya_katalog'), int):  # rancangan C: jumlah SQL yang disusun dari katalog
        timing['tanya_katalog'] = durations['tanya_katalog']
    model_aktual = [t['provider_model'] for t in timing.get('llm_call_trace') or [] if t.get('provider_model')]
    if model_aktual:  # urutan pertama muncul, tanpa duplikat
        timing['model_aktual'] = list(dict.fromkeys(model_aktual))
    if isinstance(durations.get('tanya_katalog_sql'), list):  # sidik SQL susunan katalog: dasar jalur_jawaban
        timing['tanya_katalog_sql'] = [s for s in durations['tanya_katalog_sql'][:16]
                                       if isinstance(s, str) and re.fullmatch(r'[0-9a-f]{16}', s)]
    jalur = durations.get('jalur_dipilih')  # kode dataset yang dipilih aplikasi sebelum model (jalur_katalog)
    if isinstance(jalur, str) and re.fullmatch(r'[a-z0-9_]{1,80}', jalur):
        timing['jalur_dipilih'] = jalur
    if durations.get('jalur_asal') in ('istilah', 'lanjutan'):
        timing['jalur_asal'] = durations['jalur_asal']
    if durations.get('run_sql_dibuka') == 1:
        timing['run_sql_dibuka'] = 1
    if isinstance(durations.get('ignored_arguments'), list):
        # Field tak terpakai yang dibuang (bukan ditolak); nama saja, tanpa isi.
        timing['ignored_arguments'] = [
            {'tool': str(r.get('tool', ''))[:80],
             'fields': [f for f in r.get('fields') or [] if isinstance(f, str) and (
                 f in {'answer', 'request_interpretation'}
                 # Nama field metadata asing run_sql yang dibuang (buang_field_interpretasi_asing); nama dari
                 # model, jadi dibatasi ke identifier pendek.
                 or re.fullmatch(r'request_interpretation\.[A-Za-z_]\w{0,39}', f))][:16],
             **({'kind': r['kind']} if r.get('kind') in {'greeting', 'thanks', 'help', 'refusal',
                                                          'failure_explanation', 'clarification'} else {})}
            for r in durations['ignored_arguments'][:32] if isinstance(r, dict)]
    if isinstance(durations.get('result_contexts'), list):
        timing['result_contexts'] = [
            {k: r[k] for k in ('row_count', 'rows_in_context', 'characters', 'context_complete')
             if isinstance(r.get(k), (int, bool))}
            for r in durations['result_contexts'] if isinstance(r, dict)]
    return timing


def _detik_log(milidetik) -> float | None:
    """Convert internal millisecond counters to concise seconds in app logs."""
    if not isinstance(milidetik, (int, float)):
        return None
    return round(max(0.0, float(milidetik)) / 1000.0, 3)


def _daftar_detik_log(daftar_ms) -> list[float]:
    return [
        nilai for nilai in (_detik_log(item) for item in (daftar_ms or []))
        if nilai is not None
    ]


def _kegagalan_tab_fanout_untuk_audit(tab: dict) -> dict:
    """Bentuk diagnosa aman per tab; jangan simpan SQL atau error provider mentah."""
    hasil = tab.get("_hasil_agent") or {}
    status = str(hasil.get("status") or "").upper()
    jejak = _jejak_verifier_aman(hasil)
    if tab.get("_dimensi_data_tidak_tersedia"):
        kind = "dimension_data_unavailable"
    elif status.startswith("TIMEOUT"):
        kind = "timeout"
    elif hasil.get("provider_unavailable"):
        kind = "provider_unavailable"
    elif hasil.get("provider_access_denied"):
        kind = "provider_access_denied"
    elif jejak["rejected"] > 0 and jejak["passed"] == 0:
        kind = "verifier_rejected"
    elif status == "PARTIAL" and not tab.get("_cakupan_metrik_lengkap"):
        kind = "incomplete"
    elif tab.get("error") == "tidak ada baris hasil":
        kind = "empty_result"
    else:
        kind = "query_error"

    durations = hasil.get("durasi_tahap") or {}
    timing_ms = {}
    for key, source in (("total", "total_ms"), ("provider", "llm_ms"),
                        ("verifier", "verifier_ms"), ("sql", "sql_ms")):
        value = durations.get(source)
        if isinstance(value, (int, float)) and value >= 0:
            timing_ms[key] = round(value)

    return {
        "id": str(tab.get("id") or "unknown"),
        "title": str(tab.get("title") or tab.get("label") or tab.get("id") or "Tab"),
        "kind": kind,
        **({"reason": "nilai dimensi kosong/tidak terpetakan: " + ", ".join(
            tab.get("_dimensi_data_tidak_tersedia") or [])}
           if kind == "dimension_data_unavailable" else {}),
        "verifier": jejak,
        "timing_ms": timing_ms,
    }


def _native_agent_arguments(store,domain=None):
    if store is None:
        return {}
    child=store
    if domain:
        from app.services.vanna_conversation_store import CoreConversationStore
        child=CoreConversationStore(store.pool,store.app_id,store.user_id,store.branch,
                                    stream_key='domain:'+domain)
        child.prompt_state=getattr(store,'prompt_state',{})
        child.failure_context=store.failure_context
    return {'conversation_store':child,'sdk_conversation_id':child.sdk_id}


def _penolakan_hanya_scope_role(hasil: dict | None) -> bool:
    """True only when every checked SQL was rejected solely by role scope."""
    if (not isinstance(hasil, dict)
            or hasil.get("status") not in {"DITOLAK", "PARTIAL"}
            or hasil.get("failure")):
        return False
    rejected = hasil.get("sql_ditolak") or []
    return bool(rejected) and all(
        item.get("role_scope_rejection") is True for item in rejected
    ) and int(hasil.get("jumlah_sql_dieksekusi") or 0) == 0 and int(
        hasil.get("jumlah_lolos_verifier") or 0) == 0 and int(
        hasil.get("jumlah_sql_dicek_verifier") or len(rejected)) == len(rejected)


def _identitas_tabel_di_luar_skema(hasil_tab: list[dict]) -> dict | None:
    """Identitas kegagalan bila SEMUA bagian hanya ditolak karena tabel di luar skema efektif.

    Syarat ketat: tiap bagian punya penolakan, tidak ada SQL yang dieksekusi, dan setiap
    penolakan adalah gerbang whitelist dengan kode access_denied (tabel tidak ada di skema
    efektif akun atau dilarang). Selain itu tetap dilaporkan sebagai kegagalan pemeriksaan
    biasa. Pesan tidak menuduh izin: tabel itu bisa tidak diizinkan atau memang tidak ada.
    """
    if not hasil_tab:
        return None
    for hasil in hasil_tab:
        if not isinstance(hasil, dict) or int(hasil.get("jumlah_sql_dieksekusi") or 0) > 0:
            return None
        # Gerbang "arguments" = argumen tool tidak valid (belum ada verdict SQL): bukan alasan
        # penolakan data, jadi tidak membatalkan kesimpulan dari penolakan whitelist lainnya.
        ditolak = [r for r in hasil.get("sql_ditolak") or []
                   if not r.get("meta") and r.get("gate") != "arguments"]
        if not ditolak or not all(
                r.get("gate") == "whitelist"
                and (r.get("failure") or {}).get("code") == "access_denied"
                for r in ditolak):
            return None
    from app.services.query_failure import failure as make_failure
    return make_failure("access_denied", "application_check", "sql_guard",
                        sql_executed=False, cause="table_outside_schema")


def _punya_penolakan_scope_role(hasil: dict | None) -> bool:
    return bool(isinstance(hasil, dict) and any(
        item.get("role_scope_rejection") is True
        for item in hasil.get("sql_ditolak") or []
    ))


def _failure_evidence(exc, question):
    from app.services.query_failure import from_exception
    code='provider_failure' if isinstance(exc,AIConfigError) else 'generation_failure' if isinstance(exc,VannaOutputError) else 'query_check_failed' if isinstance(exc,SqlGuardError) else None
    identity=from_exception(exc,code=code)
    return {**identity,'question':question,'completed':False,'exception_type':type(exc).__name__,
            'failure_code':identity['code']}


def _kegagalan_generasi_tanpa_sql(hasil) -> bool:
    """Kegagalan generasi sebelum SQL dieksekusi (argumen tool terpotong dsb.).

    Hanya kondisi ini yang aman diulang: belum ada data, belum ada SQL, dan
    penolakan izin/verifier tidak akan berubah bila diulang.
    """
    if not isinstance(hasil, dict):
        return False
    if int(hasil.get("jumlah_sql_dieksekusi") or 0) > 0:
        return False
    failure = hasil.get("failure") or {}
    if str(failure.get("code") or "") != "generation_failure":
        return False
    return failure.get("cause") in (None, "invalid_tool_arguments")


def _tab_perlu_diulang(hasil) -> bool:
    """True bila tab gagal karena generasi tanpa SQL, bukan karena izin/verifier.

    Hanya kegagalan generasi (termasuk argumen tool yang tidak lengkap) yang
    layak diulang sekali: penolakan scope role atau verifier tidak akan berubah
    bila diulang dan hanya membuang kuota.
    """
    if not isinstance(hasil, dict):
        return False
    # Provider gagal setelah SQL dijalankan (data sudah ada, narasi tidak pernah
    # selesai). Kegagalan provider bersifat transien, jadi layak diulang sekali.
    from app.services.answer_completion import incomplete_current_data
    if incomplete_current_data(hasil):
        return True
    return _kegagalan_generasi_tanpa_sql(hasil)


async def _refresh_recorded_sql_failure(core_pool,user,branch_code,failure):
    """Reclassify a legacy cached explanation only from its owner's audit."""
    if (failure.get('stage')!='sql_check' or failure.get('failure_code')
            or type(failure.get('audit_id')) is not int or failure.get('executed_queries',0)):
        return failure
    # Percobaan SQL tingkat log dibaca dari tabel anak (elemen JSON aslinya utuh), bukan dari `ai_json_filter`.
    # `NOT p.tunggal` membuang baris sintetis dari `generated_sql` (log tanpa `sql_attempts`): JSON tidak punya
    # elemennya, jadi hasil klasifikasi sama dengan membaca larik `sql_attempts` lama.
    rows=await core_pool.fetch(
        "SELECT p.elemen FROM audit_sql_percobaan p JOIN audit_logs a ON a.id=p.audit_id "
        "WHERE p.audit_id=$1 AND a.user_id=$2 AND a.branch_code=$3 AND p.tab='' AND NOT p.tunggal ORDER BY p.indeks",
        failure['audit_id'],user['user_id'],branch_code)
    try:
        attempts=[json.loads(r['elemen']) if isinstance(r['elemen'],str) else r['elemen'] for r in rows]
        rejected=next((a for a in reversed(attempts) if isinstance(a,dict) and not a.get('ok')),None)
    except (ValueError,TypeError):
        rejected=None
    if not rejected:return failure
    error=SqlGuardError('verifier menolak (gate '+str(rejected.get('gate'))+'): '+str(rejected.get('reason')))
    error.verification_failure={key:rejected.get(key) for key in ('gate','reason','explain')}
    evidence=_failure_evidence(error,failure.get('question',''))
    return {**failure,**evidence}
