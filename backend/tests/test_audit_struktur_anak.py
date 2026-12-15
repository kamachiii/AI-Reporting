"""Pengurai baris anak `audit_struktur.baris_llm` / `baris_sql` (spec 2026-12-15, 5.3 dan 5.4).

Murni: input `ai_json` yang sudah didecode, tanpa I/O. Aturannya harus sama dengan kueri tab lama
(`audit_log_turunan`): hanya elemen objek, `indeks` = posisi di larik asli, token hanya bila usage selaras.
Kesamaan dengan kueri lama pada data nyata dibuktikan `test_baris_python_sama_dengan_kueri_tab_lama` (integrasi).
"""
from __future__ import annotations

import json

import pytest

from app.services.audit_struktur import BarisLlm, BarisSql, baris_llm, baris_sql


def _trace(**kolom):
    return {"phase": "initial", "outcome": "response", "provider_model": "openai/gpt-x", "duration_ms": 12, **kolom}


def _usage(prompt=5, completion=2, cached=1, total=7):
    return {"prompt_tokens": prompt, "completion_tokens": completion, "cached_tokens": cached, "total_tokens": total}


def _sql(ai_json=None, generated_sql=None, status="success"):
    return baris_sql(ai_json=ai_json, generated_sql=generated_sql, status=status)


def test_elemen_non_objek_dilewati_tetapi_indeks_mengikuti_posisi():
    ai = {"stage_timing": {"llm_call_trace": [1, _trace(phase="initial"), "x", None, _trace(phase="after_tool")]},
          "sql_attempts": [None, {"sql": "SELECT 1", "ok": True}, [], {"sql": "SELECT 2", "gate": "intent"}]}
    llm = baris_llm(ai)
    assert [(b.tab, b.indeks, b.fase) for b in llm] == [("", 1, "initial"), ("", 4, "after_tool")]
    sql = _sql(ai)
    assert [(b.tab, b.indeks, b.sql) for b in sql] == [("", 1, "SELECT 1"), ("", 3, "SELECT 2")]
    assert all(isinstance(b, BarisLlm) for b in llm) and all(isinstance(b, BarisSql) for b in sql)


def test_isi_baris_llm_dari_elemen():
    asli = _trace(duration_ms=12.5, ekstra="x")
    [b] = baris_llm({"stage_timing": {"llm_call_trace": [asli]}})
    assert (b.fase, b.hasil, b.provider_model, b.durasi_ms) == ("initial", "response", "openai/gpt-x", 12.5)
    assert b.elemen == asli and isinstance(b.durasi_ms, float)
    [kosong] = baris_llm({"stage_timing": {"llm_call_trace": [{"phase": 5, "outcome": None, "duration_ms": "9"}]}})
    assert (kosong.fase, kosong.hasil, kosong.provider_model, kosong.durasi_ms) == (None, None, None, None)


@pytest.mark.parametrize("nilai", [{"sql": "SELECT 1"}, "teks", 5, True, 1.5, None, []])
def test_json_bukan_larik_menghasilkan_nol_baris(nilai):
    ai = {"stage_timing": {"llm_call_trace": nilai, "llm_per_call_usage": nilai}, "sql_attempts": nilai}
    assert baris_llm(ai) == []
    assert _sql(ai) == []


@pytest.mark.parametrize("ai", [None, "teks", 5, True, [], [{"sql_attempts": []}]])
def test_ai_json_bukan_objek_tanpa_baris_llm_dan_tanpa_attempts(ai):
    assert baris_llm(ai) == []
    assert _sql(ai) == []


def test_ai_json_none():
    assert baris_llm(None) == []
    assert _sql(None, generated_sql=None) == []
    # log tanpa ai_json tetap bisa punya SQL tunggal dari `generated_sql` (kueri lama berbuat sama)
    [b] = _sql(None, generated_sql="SELECT 1", status="success")
    assert (b.tab, b.indeks, b.tunggal, b.hasil) == ("", 0, True, "lolos")


def test_stage_timing_bukan_objek():
    assert baris_llm({"stage_timing": "teks"}) == []
    assert baris_llm({"stage_timing": [_trace()]}) == []
    assert baris_llm({"tab_stage_timing": {"a": "teks", "b": [1]}}) == []


def test_token_hanya_bila_usage_selaras():
    trace = [_trace(), _trace(phase="after_tool")]
    selaras = baris_llm({"stage_timing": {"llm_call_trace": trace, "llm_per_call_usage": [_usage(), _usage(8, 3, 0, 11)]}})
    assert [(b.token_prompt, b.token_completion, b.token_cached, b.token_total) for b in selaras] == [
        (5, 2, 1, 7), (8, 3, 0, 11)]
    for usage in ([_usage()], [_usage()] * 3, [], None, "x", {"prompt_tokens": 1}):
        rows = baris_llm({"stage_timing": {"llm_call_trace": trace, "llm_per_call_usage": usage}})
        assert len(rows) == 2
        assert all((b.token_prompt, b.token_completion, b.token_cached, b.token_total) == (None,) * 4 for b in rows)
    tanpa = baris_llm({"stage_timing": {"llm_call_trace": trace}})
    assert all(b.token_total is None for b in tanpa)


def test_token_selaras_menghitung_posisi_asli_termasuk_elemen_non_objek():
    ai = {"stage_timing": {"llm_call_trace": [5, _trace()], "llm_per_call_usage": [_usage(1, 1, 1, 2), _usage(9, 8, 7, 24)]}}
    [b] = baris_llm(ai)
    assert b.indeks == 1 and (b.token_prompt, b.token_total) == (9, 24)


def test_token_non_numerik_menjadi_none():
    usage = [{"prompt_tokens": "5", "completion_tokens": True, "cached_tokens": None, "total_tokens": [7]},
             "bukan objek", {"prompt_tokens": 1.5, "completion_tokens": float("nan"),
                             "cached_tokens": float("inf"), "total_tokens": 2}]
    rows = baris_llm({"stage_timing": {"llm_call_trace": [_trace(), _trace(), _trace()], "llm_per_call_usage": usage}})
    assert [(b.token_prompt, b.token_completion, b.token_cached, b.token_total) for b in rows] == [
        (None, None, None, None), (None, None, None, None), (None, None, None, 2)]


def test_token_float_integral_menjadi_int():
    [b] = baris_llm({"stage_timing": {"llm_call_trace": [_trace()],
                                      "llm_per_call_usage": [_usage(5.0, 2.0, 0.0, 7.0)]}})
    assert (b.token_prompt, b.token_completion, b.token_cached, b.token_total) == (5, 2, 0, 7)
    assert all(type(v) is int for v in (b.token_prompt, b.token_completion, b.token_cached, b.token_total))


def test_token_di_luar_rentang_bigint_menjadi_none():
    [b] = baris_llm({"stage_timing": {"llm_call_trace": [_trace()],
                                      "llm_per_call_usage": [_usage(2 ** 63, -(2 ** 63) - 1, 2 ** 63 - 1, 1e30)]}})
    assert (b.token_prompt, b.token_completion, b.token_cached, b.token_total) == (None, None, 2 ** 63 - 1, None)


def test_durasi_tidak_sah_menjadi_none():
    for nilai in (True, "5", None, float("nan"), float("inf"), 10 ** 400):
        [b] = baris_llm({"stage_timing": {"llm_call_trace": [_trace(duration_ms=nilai)]}})
        assert b.durasi_ms is None, nilai
    [b] = baris_llm({"stage_timing": {"llm_call_trace": [_trace(duration_ms=0)]}})
    assert b.durasi_ms == 0.0


def test_elemen_sql_bertipe_salah_menjadi_none_false_dan_ditolak_gerbang():
    # Pengganti `test_elemen_buruk_tidak_galat` tab SQL lama (yang menilai bentuk di pembaca): nilai bertipe salah
    # dinormalkan sekali di pengurai, jadi pembaca tab cukup membaca kolom.
    elem = {"sql": 5, "ok": "ya", "gate": ["x"], "reason": {"a": 1}, "meta": "ya", "duplicate_rejection": 1,
            "final_sql": 3}
    [b] = _sql({"sql_attempts": [elem]})
    assert (b.sql, b.final_sql, b.gate, b.alasan) == (None, None, None, None)
    assert (b.meta, b.duplikat, b.hasil, b.tunggal, b.elemen) == (False, False, "ditolak_gerbang", False, elem)


def test_hasil_sql_dari_elemen():
    ai = {"sql_attempts": [
        {"sql": "a", "ok": True, "gate": ""},
        {"sql": "b", "ok": False, "gate": "eksekusi", "reason": "eksekusi gagal"},
        {"sql": "c", "ok": False, "gate": "intent", "reason": "alasan", "final_sql": "c2", "meta": True,
         "duplicate_rejection": True},
        {"sql": "d", "ok": "true", "gate": "gate-tak-dikenal"},
        {"ok": 1}]}
    rows = _sql(ai)
    assert [b.hasil for b in rows] == ["lolos", "gagal_eksekusi", "ditolak_gerbang", "ditolak_gerbang", "ditolak_gerbang"]
    assert [b.gate for b in rows] == [None, "eksekusi", "intent", "gate-tak-dikenal", None]
    lolos, gagal, ditolak, _, kosong = rows
    assert (ditolak.sql, ditolak.final_sql, ditolak.alasan, ditolak.meta, ditolak.duplikat) == (
        "c", "c2", "alasan", True, True)
    assert (lolos.meta, lolos.duplikat, lolos.tunggal, gagal.alasan) == (False, False, False, "eksekusi gagal")
    assert (kosong.sql, kosong.final_sql, kosong.alasan) == (None, None, None)
    assert ditolak.elemen == ai["sql_attempts"][2]


def test_meta_dan_duplikat_hanya_true_sungguhan():
    rows = _sql({"sql_attempts": [{"meta": 1, "duplicate_rejection": "true"}, {"meta": True, "duplicate_rejection": True}]})
    assert [(b.meta, b.duplikat) for b in rows] == [(False, False), (True, True)]


def test_baris_tunggal_dari_generated_sql_bila_tanpa_attempts():
    for ai in (None, {}, {"sql_attempts": []}, {"sql_attempts": "x"}, {"sql_attempts": {"sql": "y"}}):
        [b] = _sql(ai, generated_sql="SELECT 1", status="success")
        assert (b.tab, b.indeks, b.sql, b.final_sql, b.gate, b.hasil, b.alasan) == (
            "", 0, "SELECT 1", None, None, "lolos", None)
        assert (b.meta, b.duplikat, b.tunggal, b.elemen) == (False, False, True, {"sql": "SELECT 1"})
    [gagal] = _sql({}, generated_sql="SELECT 1", status="error")
    assert gagal.hasil == "gagal_eksekusi"
    [tanpa_status] = _sql({}, generated_sql="SELECT 1", status=None)
    assert tanpa_status.hasil == "gagal_eksekusi"


def test_generated_sql_kosong_atau_spasi_tanpa_baris():
    for nilai in (None, "", "   ", 5, ["SELECT 1"]):
        assert _sql({}, generated_sql=nilai) == [], nilai


def test_generated_sql_hanya_spasi_biasa_dipangkas_seperti_btrim_lama():
    # `NULLIF(btrim(generated_sql), '')` hanya memangkas spasi; baris baru/tab tetap isi
    assert _sql({}, generated_sql="\n") != []
    [b] = _sql({}, generated_sql="  SELECT 1  ")
    assert b.sql == "  SELECT 1  "


def test_tunggal_tidak_ditambah_bila_attempts_ada():
    rows = _sql({"sql_attempts": [{"sql": "a", "ok": True}]}, generated_sql="SELECT 1")
    assert [(b.sql, b.tunggal) for b in rows] == [("a", False)]
    # larik berisi hanya elemen non-objek: tidak kosong, jadi tetap tanpa baris tunggal (kueri lama)
    assert _sql({"sql_attempts": [1, "x"]}, generated_sql="SELECT 1") == []
    # kueri lama memutuskan dari larik tingkat log saja; `tab_sql_attempts` tidak ikut menentukan
    rows = _sql({"tab_sql_attempts": {"a": [{"sql": "t", "ok": True}]}}, generated_sql="SELECT 1")
    assert [(b.tab, b.sql, b.tunggal) for b in rows] == [("", "SELECT 1", True), ("a", "t", False)]


def test_fanout_menghasilkan_baris_bertab_dan_indeks_per_tab():
    trace = [_trace(), _trace(phase="after_tool")]
    ai = {"tab_sql_attempts": {"t1": [{"sql": "a", "ok": True}, {"sql": "b", "gate": "intent"}],
                               "t2": [5, {"sql": "c", "gate": "eksekusi"}]},
          "tab_stage_timing": {"t1": {"llm_call_trace": trace, "llm_per_call_usage": [_usage(), _usage(1, 1, 1, 2)]},
                               "t2": {"llm_call_trace": [_trace(phase="sql_repair")]}}}
    sql = _sql(ai)
    assert [(b.tab, b.indeks, b.sql, b.hasil) for b in sql] == [
        ("t1", 0, "a", "lolos"), ("t1", 1, "b", "ditolak_gerbang"), ("t2", 1, "c", "gagal_eksekusi")]
    llm = baris_llm(ai)
    assert [(b.tab, b.indeks, b.fase, b.token_total) for b in llm] == [
        ("t1", 0, "initial", 7), ("t1", 1, "after_tool", 2), ("t2", 0, "sql_repair", None)]


def test_log_dengan_attempts_tingkat_log_dan_fanout_menghasilkan_keduanya():
    ai = {"sql_attempts": [{"sql": "log", "ok": True}],
          "stage_timing": {"llm_call_trace": [_trace()]},
          "tab_sql_attempts": {"t1": [{"sql": "tab", "ok": True}]},
          "tab_stage_timing": {"t1": {"llm_call_trace": [_trace(), _trace()]}}}
    assert [(b.tab, b.indeks, b.sql) for b in _sql(ai, generated_sql="x")] == [("", 0, "log"), ("t1", 0, "tab")]
    assert [(b.tab, b.indeks) for b in baris_llm(ai)] == [("", 0), ("t1", 0), ("t1", 1)]


def test_fanout_urutan_tab_mengikuti_urutan_kamus():
    ai = {"tab_sql_attempts": {"z": [{"sql": "z"}], "a": [{"sql": "a"}], "m": [{"sql": "m"}]}}
    assert [b.tab for b in _sql(ai)] == ["z", "a", "m"]


def test_fanout_bentuk_aneh_dilewati():
    ai = {"tab_sql_attempts": {"t1": "teks", "t2": {"sql": "x"}, "t3": None, "t4": 5, "": [{"sql": "kosong"}],
                               "ok": [{"sql": "ok", "ok": True}]},
          "tab_stage_timing": {"t1": None, "t2": [1], "t3": {"llm_call_trace": "x"}, "t4": {"llm_call_trace": {}},
                               "ok": {"llm_call_trace": [7, _trace()]}}}
    assert [(b.tab, b.indeks, b.sql) for b in _sql(ai)] == [("ok", 0, "ok")]
    assert [(b.tab, b.indeks) for b in baris_llm(ai)] == [("ok", 1)]
    for bentuk in ("teks", [1], 5, None, True):
        assert baris_llm({"tab_stage_timing": bentuk}) == []
        assert _sql({"tab_sql_attempts": bentuk}) == []


def test_tab_dengan_kunci_kosong_dilewati_agar_tidak_bentrok_dengan_baris_tingkat_log():
    ai = {"sql_attempts": [{"sql": "log"}], "tab_sql_attempts": {"": [{"sql": "tab"}]},
          "stage_timing": {"llm_call_trace": [_trace()]}, "tab_stage_timing": {"": {"llm_call_trace": [_trace()]}}}
    assert [(b.tab, b.indeks) for b in _sql(ai)] == [("", 0)]
    assert [(b.tab, b.indeks) for b in baris_llm(ai)] == [("", 0)]


def test_pengurai_tidak_mengubah_input():
    ai = {"stage_timing": {"llm_call_trace": [_trace()], "llm_per_call_usage": [_usage()]},
          "sql_attempts": [{"sql": "a"}], "tab_sql_attempts": {"t": [{"sql": "b"}]}}
    salinan = json.loads(json.dumps(ai))
    baris_llm(ai)
    _sql(ai, generated_sql="x")
    assert ai == salinan


# --- integrasi: sama dengan kueri tab lama pada data nyata ---------------------------------------------------
# Kueri pembanding ditulis ulang minimal di sini (bukan `cari_llm`/`cari_sql`, yang ditulis ulang Task 10). Satu
# templat untuk tingkat log dan satu untuk fan-out per tab (`jsonb_each`); aturannya sama dengan kueri lama.

_LARIK = "(CASE WHEN jsonb_typeof({j}) = 'array' THEN {j} ELSE '[]'::jsonb END)"


def _llm_lama(*, per_tab: bool) -> str:
    st = "k.st" if per_tab else "al.ai_json_filter->'stage_timing'"
    dari = ("CROSS JOIN LATERAL jsonb_each(CASE WHEN jsonb_typeof(al.ai_json_filter->'tab_stage_timing') = 'object' "
            "THEN al.ai_json_filter->'tab_stage_timing' ELSE '{}'::jsonb END) AS k(tab, st)") if per_tab else ""
    trace, usage = f"{st}->'llm_call_trace'", f"{st}->'llm_per_call_usage'"
    return f"""
SELECT al.id AS log_id, {"k.tab" if per_tab else "''::text"} AS tab, (t.ord - 1)::int AS indeks,
       t.elem->>'phase' AS fase, t.elem->>'outcome' AS hasil, t.elem->>'provider_model' AS provider_model,
       CASE WHEN jsonb_typeof(t.elem->'duration_ms') = 'number' THEN (t.elem->>'duration_ms')::numeric END AS durasi,
       CASE WHEN jsonb_typeof({usage}) = 'array' AND jsonb_typeof({trace}) = 'array'
            THEN CASE WHEN jsonb_array_length({usage}) = jsonb_array_length({trace})
                      THEN {usage}->((t.ord - 1)::int) END END AS usage
FROM audit_logs al {dari}
CROSS JOIN LATERAL jsonb_array_elements({_LARIK.format(j=trace)}) WITH ORDINALITY AS t(elem, ord)
WHERE jsonb_typeof(t.elem) = 'object' AND al.id = ANY($1::bigint[])
"""


def _sql_lama(*, per_tab: bool) -> str:
    larik = "k.v" if per_tab else "al.ai_json_filter->'sql_attempts'"
    dari = ("CROSS JOIN LATERAL jsonb_each(CASE WHEN jsonb_typeof(al.ai_json_filter->'tab_sql_attempts') = 'object' "
            "THEN al.ai_json_filter->'tab_sql_attempts' ELSE '{}'::jsonb END) AS k(tab, v)") if per_tab else ""
    percobaan = f"""
SELECT al.id AS log_id, {"k.tab" if per_tab else "''::text"} AS tab, (t.ord - 1)::int AS indeks, t.elem->>'sql' AS sql,
       t.elem->>'gate' AS gate,
       (CASE WHEN t.elem->'ok' = 'true'::jsonb THEN 'lolos' WHEN t.elem->>'gate' = 'eksekusi' THEN 'gagal_eksekusi'
             ELSE 'ditolak_gerbang' END) AS hasil, false AS tunggal
FROM audit_logs al {dari}
CROSS JOIN LATERAL jsonb_array_elements({_LARIK.format(j=larik)}) WITH ORDINALITY AS t(elem, ord)
WHERE jsonb_typeof(t.elem) = 'object' AND al.id = ANY($1::bigint[])
"""
    if per_tab:
        return percobaan
    return f"""{percobaan} UNION ALL
SELECT al.id, ''::text, 0, al.generated_sql, NULL::text,
       (CASE WHEN al.status = 'success' THEN 'lolos' ELSE 'gagal_eksekusi' END), true
FROM audit_logs al
WHERE al.id = ANY($1::bigint[])
  AND jsonb_array_length({_LARIK.format(j="al.ai_json_filter->'sql_attempts'")}) = 0
  AND NULLIF(btrim(al.generated_sql), '') IS NOT NULL
"""


_KUNCI_TOKEN = ("prompt_tokens", "completion_tokens", "cached_tokens", "total_tokens")


def _bulat_lama(nilai):
    """Token kueri lama: angka JSON apa adanya; bagi kolom bigint hanya bilangan bulat dalam rentang yang diterima."""
    if isinstance(nilai, bool) or not isinstance(nilai, (int, float)):
        return None
    return int(nilai) if float(nilai).is_integer() and abs(nilai) < 2 ** 63 else None


def _dari_kueri_llm(r):
    usage = json.loads(r["usage"]) if r["usage"] is not None else None
    usage = usage if isinstance(usage, dict) else {}
    durasi = None if r["durasi"] is None else float(r["durasi"])
    return (r["log_id"], r["tab"], r["indeks"], r["fase"], r["hasil"], r["provider_model"], durasi,
            tuple(_bulat_lama(usage.get(k)) for k in _KUNCI_TOKEN))


def _dari_kueri_sql(r):
    return (r["log_id"], r["tab"], r["indeks"], r["sql"], r["gate"] or None,  # `_baris_sql` lama: "" -> None
            r["hasil"], r["tunggal"])


def _kunci_urut(baris):
    return (baris[0], baris[1], baris[-1] if isinstance(baris[-1], bool) else False, baris[2])


def _kelompok(rows, per_tab: bool):
    """{log_id: baris}; tingkat log tetap berurutan (tunggal sesudah percobaan, indeks naik), fan-out diurut per tab."""
    hasil: dict[int, list] = {}
    for r in sorted(rows, key=_kunci_urut):
        hasil.setdefault(r[0], []).append(r)
    return hasil


def _dari_python_llm(id_log, ai, per_tab):
    return [(id_log, b.tab, b.indeks, b.fase, b.hasil, b.provider_model, b.durasi_ms,
             (b.token_prompt, b.token_completion, b.token_cached, b.token_total))
            for b in baris_llm(ai) if (b.tab != "") == per_tab]


def _dari_python_sql(id_log, ai, generated_sql, status, per_tab):
    return [(id_log, b.tab, b.indeks, b.sql, b.gate, b.hasil, b.tunggal)
            for b in baris_sql(ai_json=ai, generated_sql=generated_sql, status=status) if (b.tab != "") == per_tab]


async def _bandingkan(conn, ids, per_tab: bool):
    """Baris pengurai Python == baris kueri lama per log. Tingkat log: log tanpa kunci `tab_*`; per_tab: fan-out."""
    data = {r["id"]: r for r in await conn.fetch(
        "SELECT id, ai_json_filter::text AS ai, generated_sql, status FROM audit_logs WHERE id = ANY($1::bigint[])", ids)}
    lama_llm = _kelompok([_dari_kueri_llm(r) for r in await conn.fetch(_llm_lama(per_tab=per_tab), ids)], per_tab)
    lama_sql = _kelompok([_dari_kueri_sql(r) for r in await conn.fetch(_sql_lama(per_tab=per_tab), ids)], per_tab)
    beda = []
    for id_log, r in data.items():
        ai = None if r["ai"] is None else json.loads(r["ai"])
        py_llm = sorted(_dari_python_llm(id_log, ai, per_tab), key=_kunci_urut)
        py_sql = sorted(_dari_python_sql(id_log, ai, r["generated_sql"], r["status"], per_tab), key=_kunci_urut)
        if py_llm != lama_llm.get(id_log, []):
            beda.append(("llm", id_log))
        if py_sql != lama_sql.get(id_log, []):
            beda.append(("sql", id_log))
    return beda, len(lama_llm), len(lama_sql)


_ANEH = [
    ({"stage_timing": {"llm_call_trace": [1, _trace(), "x", _trace(phase="after_tool", duration_ms=3.5)],
                       "llm_per_call_usage": [_usage(), _usage(), _usage(), _usage(9, 8, 7, 24)]}}, "SELECT 1", "success"),
    ({"stage_timing": {"llm_call_trace": [_trace(), _trace()], "llm_per_call_usage": [_usage()]}}, None, "error"),
    ({"stage_timing": {"llm_call_trace": {"phase": "initial"}, "llm_per_call_usage": [_usage()]}}, "", "success"),
    ({"stage_timing": "teks"}, "SELECT 2", "error"),
    ({"stage_timing": {"llm_call_trace": [_trace(duration_ms="9"), _trace(duration_ms=True), _trace(duration_ms=-1.5)],
                       "llm_per_call_usage": [{"prompt_tokens": "5"}, 7, {"total_tokens": 2.5}]}}, None, "success"),
    ({"sql_attempts": [None, {"sql": "a", "ok": True, "gate": ""}, 5, {"sql": "b", "gate": "eksekusi"},
                       {"sql": "c", "ok": "true"}, {"gate": "intent"}]}, "SELECT 3", "success"),
    ({"sql_attempts": []}, "SELECT 4", "success"), ({"sql_attempts": {"sql": "x"}}, "SELECT 5", "error"),
    ({"sql_attempts": "x"}, "   ", "success"), ({"sql_attempts": [1, "x"]}, "SELECT 6", "success"),
    ({}, "\n", "success"), ("teks", "SELECT 7", "error"), (None, "SELECT 8", "success"), (None, None, "success"),
    ({"tab_ini_diabaikan": 1, "sql_attempts": [{"sql": "d", "ok": False, "gate": "budget"}]}, "SELECT 9", "success"),
]
# Bentuk fan-out (hanya per tab): tab_* aneh dan campuran dengan larik tingkat log. Kueri lama tidak punya jalur tab,
# jadi pembandingnya templat `per_tab=True` di atas, yang menerapkan aturan elemen/indeks/usage yang sama per tab.
_ANEH_TAB = [
    ({"tab_sql_attempts": {"a": [None, {"sql": "a1", "ok": True}, {"sql": "a2", "gate": "eksekusi"}], "b": "x",
                           "c": {"sql": "y"}, "d": [1, 2]},
      "tab_stage_timing": {"a": {"llm_call_trace": [5, _trace(), _trace(phase="sql_repair")],
                                 "llm_per_call_usage": [_usage(), _usage(), _usage(3, 2, 1, 6)]},
                           "b": {"llm_call_trace": [_trace()], "llm_per_call_usage": []}, "c": "x", "d": [1]}},
     None, "success"),
    ({"tab_sql_attempts": "x", "tab_stage_timing": [1]}, "SELECT 1", "success"),
    ({"sql_attempts": [{"sql": "log", "ok": True}], "stage_timing": {"llm_call_trace": [_trace()]},
      "tab_sql_attempts": {"t": [{"sql": "tab", "ok": True}]},
      "tab_stage_timing": {"t": {"llm_call_trace": [_trace(), _trace()], "llm_per_call_usage": [_usage(), _usage()]}}},
     "SELECT 2", "success"),
]


@pytest.mark.integration
def test_baris_python_sama_dengan_kueri_tab_lama():
    from tests.test_fase1_integrasi import _cabang_dan_sumber, _jalan
    from tests.test_sql_router_integrasi import _semai_log

    async def uji(conn):
        cabang, _ = await _cabang_dan_sumber(conn)
        semai = [await _semai_log(conn, cabang, ai, sql, status) for ai, sql, status in _ANEH]
        beda, _, _ = await _bandingkan(conn, semai, per_tab=False)
        assert beda == []
        semai_tab = [await _semai_log(conn, cabang, ai, sql, status) for ai, sql, status in _ANEH_TAB]
        beda, n_llm, n_sql = await _bandingkan(conn, semai_tab, per_tab=True)
        assert beda == [] and n_llm == 2 and n_sql == 2
        # tingkat log pada log fan-out semaian: baris tingkat log tetap benar
        beda, _, _ = await _bandingkan(conn, semai_tab, per_tab=False)
        assert beda == []

        # data nyata, satu kueri per jenis: log tanpa kunci `tab_*` (hitungan, indeks, hasil, gate, token sama)
        tanpa_tab = [r["id"] for r in await conn.fetch(
            "SELECT id FROM audit_logs WHERE id <> ALL($1::bigint[]) AND (ai_json_filter IS NULL "
            "OR jsonb_typeof(ai_json_filter) <> 'object' OR NOT (ai_json_filter ?| ARRAY['tab_sql_attempts', "
            "'tab_stage_timing'])) ORDER BY id", [*semai, *semai_tab])]
        beda, n_llm, n_sql = await _bandingkan(conn, tanpa_tab, per_tab=False)
        print(f"\ntanpa tab_*: {len(tanpa_tab)} log, dengan baris LLM {n_llm}, dengan baris SQL {n_sql}")
        assert beda == [], beda[:20]
        # data nyata fan-out: baris bertab sama dengan templat per-tab lama
        dengan_tab = [r["id"] for r in await conn.fetch(
            "SELECT id FROM audit_logs WHERE id <> ALL($1::bigint[]) AND jsonb_typeof(ai_json_filter) = 'object' "
            "AND ai_json_filter ?| ARRAY['tab_sql_attempts', 'tab_stage_timing'] ORDER BY id", [*semai, *semai_tab])]
        beda, n_llm, n_sql = await _bandingkan(conn, dengan_tab, per_tab=True)
        print(f"fan-out: {len(dengan_tab)} log, dengan baris LLM tab {n_llm}, dengan baris SQL tab {n_sql}")
        assert beda == [], beda[:20]
        beda, _, _ = await _bandingkan(conn, dengan_tab, per_tab=False)
        assert beda == [], beda[:20]
    _jalan(uji)
