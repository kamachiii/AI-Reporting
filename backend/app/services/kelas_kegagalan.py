"""Kelas kegagalan dari audit, untuk memutuskan perbaikan tanpa memanggil model (Pencegahan 3, 11 Des 2026).

Perbaikan hanya untuk kelas yang berulang: muncul di dua run eval atau lebih, atau di dua permintaan nyata atau
lebih (AGENTS.md bagian Menguji). Yang dihitung hanya tolakan di permintaan yang berakhir gagal (status audit bukan
success, atau kasus eval tidak lulus). Tolakan yang lalu dipulihkan model sampai jawabannya benar, misalnya pintu
keluar katalog yang sah, hanya biaya satu panggilan AI: dicatat sebagai `berakhir_benar`, tidak menjadi pekerjaan
(12 Des 2026). Kelas dibentuk otomatis dari tolakan yang tercatat di audit (alat, jenis, tag
gerbang, dan awal pesan tanpa nama/angka), jadi tidak ada daftar kelas yang perlu dipelihara dan kelas baru
langsung terlihat.
"""
from __future__ import annotations

import re
from collections import Counter, defaultdict

AMBANG_RUN = 2
AMBANG_NYATA = 2
# Kelas yang tidak gagal lagi sejak audit pertama dari RUN_TERBARU run eval terakhir berstatus "lama": jendela laporan
# mencampur kode lama dan baru, dan kelas yang sudah ditutup tidak boleh tampil sebagai pekerjaan. Kelas yang tidak
# pernah berakhir gagal diukur dari kemunculan terakhirnya.
RUN_TERBARU = 1
_TAG = re.compile(r"^\[([a-z_]+)\]\s*")
_KUTIP = re.compile(r"'[^']*'|\"[^\"]*\"|`[^`]*`")
_RUJUKAN = re.compile(r"\br_[0-9a-f]{6,}\b")
_ANGKA = re.compile(r"\d+")
_KATA = re.compile(r"[a-z_]+")


def kelas_tolakan(tolakan: dict) -> str:
    """'alat jenis/tag | pola' untuk satu tolakan audit."""
    alat = str(tolakan.get("tool") or "?")
    alasan = str(tolakan.get("reason") or "").strip()
    m = _TAG.match(alasan)
    tag = m.group(1) if m else ("argumen" if tolakan.get("kind") == "arguments" else "pesan")
    sisa = _ANGKA.sub("", _RUJUKAN.sub("", _KUTIP.sub("", alasan[m.end():] if m else alasan))).lower()
    pola = " ".join(_KATA.findall(sisa)[:6])
    return f"{alat} {tag} | {pola}"


def ringkas(baris: dict) -> dict:
    """Satu baris audit (id, status, ai_json_filter sebagai dict) menjadi ringkasan untuk laporan."""
    f = baris.get("ai_json_filter") or {}
    st = f.get("stage_timing") or {}
    evaluasi = f.get("evaluation") or {}
    return {
        "id": baris.get("id"),
        "user_id": baris.get("user_id"),
        "penguji": evaluasi.get("tester_user_id"),
        "eval": bool(evaluasi.get("case_id")),
        "gagal": baris.get("status") != "success",
        "kelas": sorted({kelas_tolakan(t) for t in st.get("tool_rejections") or [] if isinstance(t, dict)}),
        "jalur": st.get("jalur_asal") or "biasa",
        "run_sql_dibuka": st.get("run_sql_dibuka") == 1,
        "jalur_jawaban": f.get("jalur_jawaban"),
        "llm_calls": st.get("llm_calls") if isinstance(st.get("llm_calls"), int) else None,
        "pertanyaan": str(baris.get("prompt_text") or "")[:80],
    }


def laporan(ringkasan: list[dict], run_per_audit: dict[int, int], hanya_nyata: bool = False,
            kasus_gagal: set[int] | frozenset[int] = frozenset()) -> dict:
    """Hitungan jalur dan kelas. `run_per_audit`: id audit -> id run eval (dari eval_runs.detail).
    `kasus_gagal`: id audit yang kasus evalnya tidak lulus.

    Akun yang pernah tercatat sebagai penguji eval dianggap akun eval: giliran awal kasus lanjutan dan pengecekan
    ulangnya tidak membawa case_id, tetapi bukan trafik nyata.
    """
    penguji = {r["penguji"] for r in ringkasan if r.get("penguji") is not None}
    ringkasan = [{**r, "eval": r["eval"] or r.get("user_id") in penguji} for r in ringkasan]
    # Batas "lama" dihitung dari seluruh audit, sebelum eval disaring: trafik nyata tidak membawa run.
    batas = batas_terbaru(run_per_audit, {r["id"] for r in ringkasan})
    if hanya_nyata:
        ringkasan = [r for r in ringkasan if not r["eval"]]
    jalur: dict[str, Counter] = defaultdict(Counter)
    for r in ringkasan:
        j = jalur[r["jalur"]]
        j["permintaan"] += 1
        j["gagal"] += r["gagal"]
        j["run_sql_dibuka"] += r["run_sql_dibuka"]
        j["dengan_tolakan"] += bool(r["kelas"])
        if r["llm_calls"] is not None:
            j["llm_calls"] += r["llm_calls"]
            j["_dengan_llm"] += 1
    kelas: dict[str, dict] = {}
    for r in ringkasan:
        for k in r["kelas"]:
            d = kelas.setdefault(k, {"permintaan": 0, "berakhir_benar": 0, "nyata": 0, "run": set(),
                                     "contoh": [], "_contoh_benar": [], "terakhir": None,
                                     "terakhir_gagal": None})
            d["permintaan"] += 1
            d["terakhir"] = max(d["terakhir"] or 0, r["id"] or 0)
            contoh = f"#{r['id']} {r['pertanyaan']}"
            if not (r["gagal"] or r["id"] in kasus_gagal):
                d["berakhir_benar"] += 1
                d["_contoh_benar"].append(contoh)
                continue
            d["terakhir_gagal"] = max(d["terakhir_gagal"] or 0, r["id"] or 0)
            if r["eval"]:
                if r["id"] in run_per_audit:
                    d["run"].add(run_per_audit[r["id"]])
            else:
                d["nyata"] += 1
            d["contoh"].append(contoh)
    for d in kelas.values():
        # Contoh yang berakhir gagal didahulukan; yang berakhir benar hanya mengisi sisa tempat.
        d["contoh"] = (d["contoh"] + d.pop("_contoh_benar"))[:3]
        d["run"] = sorted(d["run"])
        acuan = d["terakhir_gagal"] if d["terakhir_gagal"] is not None else d["terakhir"]
        d["lama"] = batas is not None and acuan < batas
        d["layak_ditangani"] = not d["lama"] and (len(d["run"]) >= AMBANG_RUN or d["nyata"] >= AMBANG_NYATA)
    return {
        "permintaan": len(ringkasan),
        "nyata": sum(not r["eval"] for r in ringkasan),
        "jalur": {k: {**{a: b for a, b in v.items() if not a.startswith("_")},
                      "llm_rata": round(v["llm_calls"] / v["_dengan_llm"], 2) if v["_dengan_llm"] else None}
                  for k, v in jalur.items()},
        "batas_terbaru": batas,
        "kelas": dict(sorted(kelas.items(), key=lambda kv: (
            -kv[1]["layak_ditangani"], kv[1]["lama"], -kv[1]["permintaan"]))),
    }


def batas_terbaru(run_per_audit: dict[int, int], audit_dalam_laporan: set) -> int | None:
    """Id audit pertama dari RUN_TERBARU run eval terakhir di jendela laporan; None bila tidak ada run."""
    run_audit: dict[int, list[int]] = defaultdict(list)
    for audit_id, run_id in run_per_audit.items():
        if audit_id in audit_dalam_laporan:
            run_audit[run_id].append(audit_id)
    terbaru = sorted(run_audit)[-RUN_TERBARU:]
    return min(min(run_audit[r]) for r in terbaru) if terbaru else None
