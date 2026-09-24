"""M9/M10 - Bandingkan artefak JSON skenario A / A' / B / B' / C / C'.

Skrip ini membaca artefak hasil di `_artefak/` dan menyusun tabel perbandingan.
Sengaja menghitung ulang verdict dari `sql_final` + `tabel_final` yang tersimpan,
supaya kriteria v1 (asli 02a/02b) dan v2 (koreksi KB) diterapkan SERAGAM ke semua
skenario - bukan membandingkan angka yang dihitung dengan kriteria berbeda.

Jalankan (dari root repo):
    backend\\.venv\\Scripts\\python.exe backend\\poc_vanna\\_bandingkan_skenario.py
"""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

DIR_POC = Path(__file__).resolve().parent
ARTEFAK = DIR_POC / "_artefak"

spec = importlib.util.spec_from_file_location(
    "gen02c", DIR_POC / "02c_generate_withkb.py"
)
gen = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gen)  # type: ignore[union-attr]

# Berkas, label, dan apakah artefak memuat hasil eksekusi (untuk cek ground truth)
BERKAS = [
    ("hasil_A_verifier.json", "A  Vanna + verifier (tanpa KB)", False),
    ("hasil_A2_verifier_tanpa_kb.json", "A' Kontrol verifier tanpa KB (M10)", True),
    ("hasil_B_noverifier.json", "B  Vanna tanpa verifier (tanpa KB)", False),
    ("hasil_C_kontrol_tanpa_kb.json", "B' Kontrol tanpa KB (harness M9)", True),
    ("hasil_C_rules_only_tanpa_fewshot.json", "C' Vanna + KB rules-only", True),
    ("hasil_C_withkb.json", "C  Vanna + KB penuh", True),
    ("hasil_D_kb_verifier.json", "D  Vanna + KB + verifier 6 gerbang", True),
]

KOLOM = [
    ("Skenario", 34),
    ("KB", 8),
    ("Verifier", 9),
    ("SQL", 5),
    ("v1", 5),
    ("v2", 5),
    ("Jawaban GT", 11),
    ("Total (s)", 10),
    ("Rata (s)", 9),
    ("Query meta", 11),
]


def label_verifier(d: dict) -> str:
    """aktif / nonaktif dari deskripsi `verifier` yang disimpan artefak."""
    teks = str(d.get("verifier") or "")
    return "nonaktif" if "TIDAK DIPASANG" in teks.upper() else "aktif"


def muat(nama: str) -> dict | None:
    p = ARTEFAK / nama
    if not p.exists():
        return None
    return json.loads(p.read_text(encoding="utf-8"))


def hitung_meta(r: dict) -> int:
    """Jumlah query meta (information_schema/pg_catalog) per pertanyaan.

    Selalu dihitung ulang dari `semua_sql` supaya seragam untuk semua artefak -
    sebagian artefak lama (02a/02b) tidak menyimpan field `jumlah_query_meta`,
    sehingga membaca field itu apa adanya akan melaporkan 0 secara menyesatkan.
    """
    return sum(1 for s in (r.get("semua_sql") or []) if gen.query_meta(s))


def ringkas(d: dict, ada_hasil_eksekusi: bool) -> dict:
    pertanyaan = d.get("pertanyaan") or []
    v1 = v2 = 0
    for r in pertanyaan:
        idx = int(r.get("no") or 0)
        sql = r.get("sql_final")
        tabel = r.get("tabel_final") or []
        if gen.verdict_v1(idx, sql, tabel)["verdict"] == "SESUAI DOMAIN":
            v1 += 1
        if gen.verdict_v2(idx, sql, tabel)["verdict"] == "SESUAI DOMAIN":
            v2 += 1

    if ada_hasil_eksekusi:
        cocok = sum(1 for r in pertanyaan if (r.get("jawaban") or {}).get("cocok"))
        gt = f"{cocok}/{len(pertanyaan)}"
    else:
        gt = "n/a"

    total = round(sum(float(r.get("durasi_s") or 0) for r in pertanyaan), 2)
    n = len(pertanyaan) or 1
    kb = d.get("kb") or {}
    if not kb.get("aktif"):
        label_kb = "tidak"
    elif kb.get("few_shot_disertakan") is False:
        label_kb = "aturan"
    elif kb.get("few_shot_disertakan") is True:
        label_kb = "penuh"
    elif kb:
        # artefak lama yang belum menyimpan kunci ablation
        label_kb = "penuh?"
    else:
        label_kb = "tidak"

    return {
        "kb": label_kb,
        "verifier": label_verifier(d),
        "sql": sum(1 for r in pertanyaan if r.get("sql_final")),
        "n": len(pertanyaan),
        "v1": v1,
        "v2": v2,
        "gt": gt,
        "total": total,
        "rata": round(total / n, 2),
        "meta": sum(hitung_meta(r) for r in pertanyaan),
    }


def main() -> int:
    print("=" * 108)
    print("PERBANDINGAN SKENARIO - POC Vanna 2.0 (DB clone poc_vanna_tenant, LLM glm-5.3-flash-promo)")
    print("=" * 108)
    print("v1 = kriteria struktural asli 02a/02b (Q4 mewajibkan srvt_wo.totalestimasibiaya)")
    print("v2 = kriteria koreksi KB     (Q4 memakai srvt_faktur.grandtotal)")
    print()

    baris = []
    for nama, label, ada_hasil in BERKAS:
        d = muat(nama)
        if d is None:
            print(f"[lewat] {nama} - belum ada")
            continue
        s = ringkas(d, ada_hasil)
        baris.append((label, s))
        print(f"{label:40s} KB={s['kb']:6s} verifier={s['verifier']:8s} SQL={s['sql']}/{s['n']}  "
              f"v1={s['v1']}/{s['n']}  v2={s['v2']}/{s['n']}  GT={s['gt']:5s}  "
              f"{s['total']:7.2f}s total / {s['rata']:6.2f}s rata  meta={s['meta']}")

    print()
    print("| " + " | ".join(h for h, _ in KOLOM) + " |")
    print("|" + "|".join("-" * (w + 2) for _, w in KOLOM) + "|")
    for label, s in baris:
        nilai = [
            label, s["kb"], s["verifier"], f"{s['sql']}/{s['n']}", f"{s['v1']}/{s['n']}",
            f"{s['v2']}/{s['n']}", s["gt"], f"{s['total']:.2f}", f"{s['rata']:.2f}", str(s["meta"]),
        ]
        print("| " + " | ".join(nilai) + " |")

    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    raise SystemExit(main())
