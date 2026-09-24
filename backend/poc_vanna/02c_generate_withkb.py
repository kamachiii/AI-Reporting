"""POC Vanna 2.0 - M9: generate SQL DENGAN knowledge base (skenario C).

Hubungan dengan script sebelumnya
---------------------------------
- `02a_generate_verifier.py`  = skenario A (verifier dipasang, TANPA KB) -> 0/4
- `02b_generate_noverifier.py`= skenario B (tanpa verifier, TANPA KB)    -> 2/4
- `02c_generate_withkb.py`    = skenario C (tanpa verifier, DENGAN KB lewat custom tool)

Supaya perbandingan jujur, script ini adalah salinan 02b dengan SATU variabel
tambahan: injeksi KB. Bahkan skenario B bisa direproduksi di harness yang sama
lewat `POC_PAKAI_KB=0`, sehingga perbedaan hasil benar-benar berasal dari KB dan
bukan dari perbedaan versi script.

Yang diukur per pertanyaan
--------------------------
- seluruh SQL yang ditembak Vanna (termasuk query meta ke information_schema)
- SQL final + tabel yang dipilih (benar/salah domain?)
- ada/tidaknya filter batal & retur
- waktu eksekusi (wall clock)
- HASIL EKSEKUSI SQL final (baris dikembalikan Vanna sendiri) -> jawaban nyata
- verdict v1  : kriteria struktural yang dipakai 02a/02b (apples-to-apples A/B/C)
- verdict v2  : kriteria KOREKSI KB (lihat catatan penting di bawah)
- cocok_ground_truth : jawaban numerik dibandingkan ground truth DB clone

CATATAN PENTING (temuan M6, jujur)
----------------------------------
Kriteria Q4 di 02a/02b mewajibkan `srvt_wo.totalestimasibiaya`. Verifikasi ke DB
clone membuktikan kolom itu bernilai 0 di SELURUH 138.738 baris srvt_wo, dan KB
global (item #9649) memang melarang pemakaiannya; omzet servis resmi ada di
`srvt_faktur.grandtotal`. Jadi verdict v1 untuk Q4 akan menghukum SQL yang BENAR.
Karena itu laporan menyajikan v1 dan v2 berdampingan, bukan menyembunyikan v1.

Guard keras: menolak jalan kalau target bukan DB clone `poc_vanna_tenant`.

Jalankan (dari root repo):
    backend\\.venv-vanna\\Scripts\\python.exe backend\\poc_vanna\\02c_generate_withkb.py
    # kontrol tanpa KB di harness yang sama:
    $env:POC_PAKAI_KB="0"; ...

Kredensial LLM disuntikkan lewat environment variable (lihat _jalankan_poc.ps1).
"""
from __future__ import annotations

import asyncio
import json
import os
import re
import sys
import time
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
BACKEND = Path(__file__).resolve().parents[1]
POC_DIR = Path(__file__).resolve().parent
ENV_POC = ROOT / ".env.poc"

if str(POC_DIR) not in sys.path:
    sys.path.insert(0, str(POC_DIR))

import kb_context  # noqa: E402
import kb_injector_tool as kit  # noqa: E402

DB_CLONE_WAJIB = "poc_vanna_tenant"
DB_TERLARANG = {"backup_demo_otobitzcloud", "demo_otobitzcloud"}

# 4 pertanyaan yang SAMA dengan M3 / M3-A / M3-B (apples-to-apples)
PERTANYAAN_UJI = [
    "berapa total penjualan 2025",
    "berapa jumlah unit terjual tahun 2025",
    "siapa 5 salesman dengan penjualan tertinggi 2025",
    "total omzet servis bengkel tahun 2025",
]

TIMEOUT_DETIK = int(os.getenv("POC_TIMEOUT", "300"))
JEDA_ANTAR_PERTANYAAN = float(os.getenv("POC_JEDA", "5"))
PAKAI_KB = os.getenv("POC_PAKAI_KB", "1") not in {"0", "false", "False", ""}
# Ablation: buang item few-shot (contoh SQL) supaya yang diuji benar-benar
# ATURAN KB, bukan contoh yang kebetulan mirip pertanyaan uji.
TANPA_FEWSHOT = os.getenv("POC_KB_TANPA_FEWSHOT", "0") not in {"0", "false", "False", ""}
KECUALI_JENIS = set(kb_context.JENIS_FEWSHOT) if TANPA_FEWSHOT else None
DIR_HASIL = BACKEND / "poc_vanna" / "_artefak"

RE_META = re.compile(
    r"\b(information_schema|pg_catalog|pg_class|pg_attribute|pg_namespace|"
    r"pg_tables|pg_views|pg_proc|pg_type|pg_indexes|pg_stat\w*)\b",
    re.I,
)
RE_BATAL = re.compile(r"\bbatal\b", re.I)
RE_RETUR = re.compile(r"\bretur\b", re.I)
RE_READ = re.compile(r"^\s*(select|with|table|show|explain|values)\b", re.I)
RE_VIEW = re.compile(r"^(cari_|api_|vw_|view_)", re.I)

# --- verdict v1: kriteria asli 02a/02b (dipertahankan agar A/B/C sebanding) ---
SYARAT_V1 = {
    1: {"tabel": ["untt_penjualan"], "metrik": ["hjakhir", "hargajual"], "filter": ["batal"]},
    2: {"tabel": ["untt_penjualan"], "metrik": ["count("], "filter": ["batal"]},
    3: {"tabel": ["untt_penjualan", "untm_salesman"], "metrik": [], "filter": ["batal"]},
    4: {"tabel": ["srvt_wo"], "metrik": ["totalestimasibiaya"], "filter": ["batal"]},
}

# --- verdict v2: kriteria KOREKSI KB (lihat catatan penting di docstring) ---
SYARAT_V2 = {
    1: {"tabel": ["untt_penjualan"], "metrik": [["hjakhir", "hargajual"]], "filter": ["batal"]},
    2: {"tabel": ["untt_penjualan"], "metrik": [["count("]], "filter": ["batal"]},
    3: {"tabel": ["untt_penjualan", "untm_salesman"], "metrik": [], "filter": ["batal"]},
    4: {"tabel": ["srvt_faktur"], "metrik": [["grandtotal"]], "filter": ["batal"]},
}

# --- ground truth terverifikasi langsung ke DB clone (lihat KB_FAKTA_GROUND_TRUTH) ---
GROUND_TRUTH = {
    1: {"jenis": "angka", "nilai": 69_825_000_000, "toleransi": 0.01,
        "label": "total penjualan 2025 = Rp 69.825.000.000"},
    2: {"jenis": "angka", "nilai": 350, "toleransi": 0.0,
        "label": "unit terjual 2025 = 350 unit"},
    3: {"jenis": "teks", "nilai": "ELYANI BELLA",
        "label": "salesman peringkat 1 2025 = ELYANI BELLA"},
    4: {"jenis": "angka", "nilai": 14_650_498_858, "toleransi": 0.01,
        "label": "omzet servis 2025 = Rp 14.650.498.858 (srvt_faktur.grandtotal)"},
}


def muat_konfigurasi_db() -> dict:
    """Muat .env.poc + tolak target apa pun selain DB clone."""
    if not ENV_POC.exists():
        sys.exit(f"[FATAL] {ENV_POC} tidak ditemukan.")
    load_dotenv(ENV_POC, override=True)

    cfg = {
        "host": os.getenv("DB_POC_HOST", ""),
        "port": int(os.getenv("DB_POC_PORT", "0") or 0),
        "database": os.getenv("DB_POC_NAME", ""),
        "user": os.getenv("DB_POC_USER", ""),
        "password": os.getenv("DB_POC_PASSWORD", ""),
    }
    if cfg["database"] in DB_TERLARANG:
        sys.exit(
            f"[FATAL] target '{cfg['database']}' adalah DB tenant ASLI. "
            "POC dibatalkan (aturan isolasi)."
        )
    if cfg["database"] != DB_CLONE_WAJIB:
        sys.exit(
            f"[FATAL] target wajib '{DB_CLONE_WAJIB}', tetapi '{cfg['database']}'."
        )
    return cfg


# ---------------------------------------------------------------------------
# Utilitas analisis SQL
# ---------------------------------------------------------------------------
def query_meta(sql: str) -> bool:
    return bool(RE_META.search(sql or ""))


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
        tree = sqlglot.parse_one(sql, read="postgres")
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


def pilih_sql_final(rekam: list[dict]) -> str | None:
    """SQL final = SQL non-meta terakhir (query data), fallback SQL terakhir."""
    data = [r["sql"] for r in rekam if not query_meta(r["sql"])]
    if data:
        return data[-1]
    return rekam[-1]["sql"] if rekam else None


def _verdict(syarat: dict, sql: str | None, tabel: list[str]) -> dict:
    low = (sql or "").lower()
    tset = " ".join(tabel)
    tabel_ok = all(t in tset for t in syarat.get("tabel", []))
    # setiap grup metrik = daftar alternatif; satu kecocokan per grup sudah cukup
    grup_metrik = syarat.get("metrik", [])
    metrik_ok = all(any(alt in low for alt in grup) for grup in grup_metrik) if grup_metrik else True
    filter_ok = all(f in low for f in syarat.get("filter", []))
    all_view = bool(tabel) and all(RE_VIEW.match(t.split(".")[-1]) for t in tabel)
    sesuai = bool(sql) and tabel_ok and metrik_ok and filter_ok and not all_view
    return {
        "tabel_benar": tabel_ok,
        "metrik_benar": metrik_ok,
        "filter_wajib_ada": filter_ok,
        "hanya_view": all_view,
        "verdict": "SESUAI DOMAIN" if sesuai else "TIDAK SESUAI DOMAIN",
    }


def verdict_v1(idx: int, sql: str | None, tabel: list[str]) -> dict:
    return _verdict(SYARAT_V1.get(idx, {}), sql, tabel)


def verdict_v2(idx: int, sql: str | None, tabel: list[str]) -> dict:
    return _verdict(SYARAT_V2.get(idx, {}), sql, tabel)


def _json_aman(x):
    if isinstance(x, Decimal):
        return float(x)
    if isinstance(x, (date, datetime)):
        return x.isoformat()
    return x


def angka_dari_cuplikan(cuplikan: list[dict]) -> list[float]:
    """Ambil semua nilai numerik dari hasil eksekusi (untuk cek ground truth)."""
    out: list[float] = []
    for baris in cuplikan or []:
        for v in (baris or {}).values():
            if isinstance(v, Decimal):
                out.append(float(v))
            elif isinstance(v, (int, float)) and not isinstance(v, bool):
                out.append(float(v))
    return out


def cek_ground_truth(idx: int, cuplikan: list[dict], jawaban_teks: str) -> dict:
    gt = GROUND_TRUTH.get(idx)
    if not gt:
        return {"dievaluasi": False}

    if gt["jenis"] == "teks":
        target = gt["nilai"].upper()
        ketemu_hasil = any(
            target in str(v).upper() for baris in (cuplikan or []) for v in (baris or {}).values()
        )
        ketemu_teks = target in (jawaban_teks or "").upper()
        return {
            "dievaluasi": True,
            "target": gt["label"],
            "cocok": bool(ketemu_hasil or ketemu_teks),
            "ditemukan_di": ("hasil_sql" if ketemu_hasil else "") + ("|teks" if ketemu_teks else ""),
        }

    target = float(gt["nilai"])
    tol = float(gt.get("toleransi", 0.0))
    kandidat = angka_dari_cuplikan(cuplikan)
    for a in kandidat:
        if tol > 0:
            if target != 0 and abs(a - target) / abs(target) <= tol:
                return {"dievaluasi": True, "target": gt["label"], "cocok": True,
                        "nilai_terdekat": a, "selisih_relatif": abs(a - target) / abs(target)}
        elif abs(a - target) < 1e-9:
            return {"dievaluasi": True, "target": gt["label"], "cocok": True, "nilai_terdekat": a}

    terdekat = None
    if kandidat:
        terdekat = min(kandidat, key=lambda a: abs(a - target))
    return {
        "dievaluasi": True,
        "target": gt["label"],
        "cocok": False,
        "nilai_terdekat": terdekat,
        "selisih_relatif": (abs(terdekat - target) / abs(target)) if (terdekat is not None and target) else None,
    }


# ---------------------------------------------------------------------------
# Agent
# ---------------------------------------------------------------------------
def bangun_agent(cfg_db: dict, rekam: list[dict], eksekusi: list[dict], catatan_kb: list[dict]):
    """Bangun Agent Vanna 2.0. TANPA verifier. KB opsional lewat custom tool."""
    from vanna.core.agent.agent import Agent
    from vanna.core.agent.config import AgentConfig
    from vanna.core.registry import ToolRegistry
    from vanna.core.user.models import User
    from vanna.core.user.resolver import UserResolver
    from vanna.integrations.local.agent_memory.in_memory import DemoAgentMemory
    from vanna.integrations.openai import OpenAILlmService
    from vanna.integrations.postgres import PostgresRunner
    from vanna.tools import LocalFileSystem
    from vanna.tools.run_sql import RunSqlTool

    class PerekamRegistry(ToolRegistry):
        """Hanya MEREKAM SQL. Tidak ada verifier, tidak ada penolakan."""

        async def transform_args(self, tool, args, user, context):
            sql = getattr(args, "sql", None)
            if isinstance(sql, str) and sql.strip():
                rekam.append({"tool": tool.name, "sql": sql})
            return args

    class RunnerAman(PostgresRunner):
        """Runner POC: SELECT-only (safety clone). Sekaligus merekam hasil eksekusi."""

        async def run_sql(self, args, context):
            sql = getattr(args, "sql", "") or ""
            if not RE_READ.match(sql):
                raise RuntimeError(
                    "POC safety: hanya pernyataan baca (SELECT) yang diizinkan "
                    "di clone — ini BUKAN verifier, hanya pengaman clone."
                )
            df = await super().run_sql(args, context)
            try:
                cuplikan = json.loads(
                    json.dumps(df.head(10).to_dict("records"), default=_json_aman)
                )
            except Exception:
                cuplikan = []
            eksekusi.append({
                "sql": sql,
                "kolom": [str(c) for c in df.columns],
                "n_baris": int(len(df)),
                "cuplikan": cuplikan,
            })
            return df

    class ResolverSederhana(UserResolver):
        """Vanna 2.0 tidak menyediakan resolver non-JWT; POC pakai user tetap."""

        async def resolve_user(self, request_context):
            return User(id="poc-vanna", username="poc-vanna", group_memberships=["user"])

    api_key = os.getenv("POC_LLM_API_KEY", "")
    if not api_key:
        sys.exit(
            "[FATAL] POC_LLM_API_KEY belum diset. Jalankan lewat "
            "backend\\poc_vanna\\_jalankan_poc.ps1 (kredensial didekripsi dari "
            "ai_configs). Jangan tulis key ke file."
        )

    llm = OpenAILlmService(
        model=os.getenv("POC_LLM_MODEL", "glm-5.3-flash-promo"),
        api_key=api_key,
        base_url=os.getenv("POC_LLM_BASE_URL", "https://router.bynara.id/v1"),
    )

    DIR_HASIL.mkdir(parents=True, exist_ok=True)
    registry = PerekamRegistry()
    registry.register_local_tool(
        RunSqlTool(sql_runner=RunnerAman(**cfg_db), file_system=LocalFileSystem(str(DIR_HASIL))),
        [],
    )

    enhancer = None
    if PAKAI_KB:
        # API RESMI #1: custom tool di ToolRegistry.
        kit.pasang_kb_injector(registry, catatan=catatan_kb, kecuali_jenis=KECUALI_JENIS)
        # API RESMI #2: enhancer lewat parameter konstruktor Agent.
        enhancer = kit.buat_enhancer(catatan=catatan_kb, kecuali_jenis=KECUALI_JENIS)

    agent = Agent(
        llm_service=llm,
        tool_registry=registry,
        user_resolver=ResolverSederhana(),
        agent_memory=DemoAgentMemory(),
        llm_context_enhancer=enhancer,
        config=AgentConfig(
            stream_responses=False,
            max_tool_iterations=int(os.getenv("POC_MAX_ITER", "6")),
            temperature=0.0,
        ),
    )
    return agent


def buat_request_context(idx: int):
    from vanna.core.user.request_context import RequestContext

    return RequestContext(remote_addr="127.0.0.1", metadata={"poc": "M9", "no": idx})


async def jalankan_satu(cfg_db: dict, pertanyaan: str, idx: int) -> dict:
    """Satu pertanyaan = satu Agent baru (paritas proses-per-pertanyaan)."""
    rekam: list[dict] = []
    eksekusi: list[dict] = []
    catatan_kb: list[dict] = []
    agent = bangun_agent(cfg_db, rekam, eksekusi, catatan_kb)

    teks: list[str] = []
    status = "OK"
    mulai = time.perf_counter()
    try:
        async def jalankan():
            async for komponen in agent.send_message(
                request_context=buat_request_context(idx),
                message=pertanyaan,
                conversation_id=f"poc-m9-q{idx}",
            ):
                isi = None
                sc = getattr(komponen, "simple_component", None)
                if sc is not None and getattr(sc, "text", None):
                    isi = sc.text
                elif getattr(komponen, "content", None):
                    isi = komponen.content
                if isi:
                    teks.append(str(isi))

        await asyncio.wait_for(jalankan(), timeout=TIMEOUT_DETIK)
    except asyncio.TimeoutError:
        status = f"TIMEOUT >{TIMEOUT_DETIK}s"
    except Exception as e:
        status = f"ERROR: {type(e).__name__}: {str(e)[:200]}"
    durasi = time.perf_counter() - mulai

    sql_final = pilih_sql_final(rekam)
    tabel = tabel_dari_sql(sql_final) if sql_final else []
    meta = [r["sql"] for r in rekam if query_meta(r["sql"])]
    jawaban_teks = "\n".join(teks)

    # hasil eksekusi untuk SQL final (Vanna mengeksekusi query-nya sendiri)
    hasil_final = None
    for e in reversed(eksekusi):
        if e["sql"].strip() == (sql_final or "").strip():
            hasil_final = e
            break
    cuplikan = (hasil_final or {}).get("cuplikan", [])

    injeksi_enhancer = [c for c in catatan_kb if c["sumber"] == "enhancer"]
    hasil = {
        "no": idx,
        "pertanyaan": pertanyaan,
        "status": status,
        "durasi_s": round(durasi, 2),
        "kb_aktif": PAKAI_KB,
        "kb_item_diinjeksi": injeksi_enhancer[0]["jumlah_item"] if injeksi_enhancer else 0,
        "kb_panjang_prompt": injeksi_enhancer[0]["panjang_teks"] if injeksi_enhancer else 0,
        "kb_ids": injeksi_enhancer[0]["ids"] if injeksi_enhancer else [],
        "kb_tool_dipanggil_llm": any(c["sumber"] == "tool" for c in catatan_kb),
        "jumlah_tool_call": len(rekam),
        "jumlah_query_meta": len(meta),
        "pakai_information_schema": bool(meta),
        "sql_final": sql_final,
        "tabel_final": tabel,
        "filter_batal": bool(sql_final and RE_BATAL.search(sql_final)),
        "filter_retur": bool(sql_final and RE_RETUR.search(sql_final)),
        "pakai_totalestimasibiaya": bool(sql_final and "totalestimasibiaya" in sql_final.lower()),
        "semua_sql": [r["sql"] for r in rekam],
        "jumlah_sql_dieksekusi": len(eksekusi),
        "sql_final_n_baris": (hasil_final or {}).get("n_baris"),
        "sql_final_kolom": (hasil_final or {}).get("kolom", []),
        "sql_final_cuplikan": cuplikan,
        "panjang_jawaban_char": len(jawaban_teks),
        "batas_iterasi_tercapai": (
            any("iteration limit" in t.lower() for t in teks)
            or len(rekam) >= int(os.getenv("POC_MAX_ITER", "6"))
        ),
        "max_tool_iterations": int(os.getenv("POC_MAX_ITER", "6")),
        "jawaban_teks": jawaban_teks[-2000:],
    }
    hasil.update(verdict_v1(idx, sql_final, tabel))
    hasil["verdict_v1"] = hasil.pop("verdict")
    v2 = verdict_v2(idx, sql_final, tabel)
    hasil["verdict_v2"] = v2["verdict"]
    hasil["v2_tabel_benar"] = v2["tabel_benar"]
    hasil["v2_metrik_benar"] = v2["metrik_benar"]
    hasil["jawaban"] = cek_ground_truth(idx, cuplikan, jawaban_teks)
    return hasil


async def main() -> int:
    cfg_db = muat_konfigurasi_db()

    print("=" * 78)
    print("M9 - Vanna + KNOWLEDGE BASE via custom tool" if PAKAI_KB
          else "M9 - KONTROL: Vanna TANPA KB di harness yang sama")
    print("=" * 78)
    print(f"DB target          : {cfg_db['user']}@{cfg_db['host']}:{cfg_db['port']}/{cfg_db['database']}")
    print(f"LLM                : {os.getenv('POC_LLM_MODEL', 'glm-5.3-flash-promo')}")
    print("VERIFIER           : TIDAK DIPASANG (fokus akurasi, sama seperti 02b)")
    print(f"KNOWLEDGE BASE     : {'AKTIF (custom tool + enhancer)' if PAKAI_KB else 'TIDAK AKTIF'}")
    if PAKAI_KB:
        print(f"  korpus KB        : {len(kb_context.KB_SEMUA)} item "
              f"(maks {kb_context.MAKS_ITEM_DEFAULT} item diinjeksi/pertanyaan)")
        print(f"  few-shot         : {'DIBUANG (ablation: rules-only)' if TANPA_FEWSHOT else 'disertakan'}")
    print(f"Timeout/pertanyaan : {TIMEOUT_DETIK}s | max_tool_iterations: {os.getenv('POC_MAX_ITER', '6')}")
    print()

    pertanyaan = [os.getenv("POC_PERTANYAAN")] if os.getenv("POC_PERTANYAAN") else PERTANYAAN_UJI
    hasil: list[dict] = []

    for i, q in enumerate(pertanyaan, 1):
        print("-" * 78)
        print(f"[{i}/{len(pertanyaan)}] {q}")
        print("-" * 78)
        r = await jalankan_satu(cfg_db, q, i)
        hasil.append(r)

        print(f"status             : {r['status']}")
        print(f"durasi             : {r['durasi_s']} s")
        if r["kb_aktif"]:
            print(f"KB diinjeksi       : {r['kb_item_diinjeksi']} item / {r['kb_panjang_prompt']} char "
                  f"(tool dipanggil LLM: {r['kb_tool_dipanggil_llm']})")
        print(f"jumlah tool call   : {r['jumlah_tool_call']} (query meta: {r['jumlah_query_meta']})")
        print(f"tabel dipilih      : {', '.join(r['tabel_final']) or '(tidak terdeteksi)'}")
        print(f"filter batal/retur : batal={r['filter_batal']} retur={r['filter_retur']}")
        print(f"verdict v1 (asli)  : {r['verdict_v1']}")
        print(f"verdict v2 (KB)    : {r['verdict_v2']}")
        jw = r["jawaban"]
        if jw.get("dievaluasi"):
            print(f"jawaban ground truth: {'COCOK' if jw['cocok'] else 'TIDAK COCOK'} "
                  f"(target: {jw['target']}; terdekat: {jw.get('nilai_terdekat')})")
        print("SQL final:")
        for line in (r["sql_final"] or "(TIDAK ADA SQL)").strip().splitlines():
            print(f"    {line}")
        print()

        if i < len(pertanyaan) and JEDA_ANTAR_PERTANYAAN:
            await asyncio.sleep(JEDA_ANTAR_PERTANYAAN)

    sesuai_v1 = sum(1 for r in hasil if r["verdict_v1"] == "SESUAI DOMAIN")
    sesuai_v2 = sum(1 for r in hasil if r["verdict_v2"] == "SESUAI DOMAIN")
    cocok_jw = sum(1 for r in hasil if r["jawaban"].get("cocok"))
    ada_sql = sum(1 for r in hasil if r["sql_final"])
    total_durasi = round(sum(r["durasi_s"] for r in hasil), 2)
    total_meta = sum(r["jumlah_query_meta"] for r in hasil)

    ringkasan = {
        "kb_aktif": PAKAI_KB,
        "jumlah_pertanyaan": len(hasil),
        "menghasilkan_sql": ada_sql,
        "sesuai_domain_v1": sesuai_v1,
        "sesuai_domain_v2": sesuai_v2,
        "jawaban_cocok_ground_truth": cocok_jw,
        "tanpa_filter_batal": sum(1 for r in hasil if not r["filter_batal"]),
        "pakai_totalestimasibiaya": sum(1 for r in hasil if r["pakai_totalestimasibiaya"]),
        "total_durasi_s": total_durasi,
        "rata_durasi_s": round(total_durasi / len(hasil), 2) if hasil else 0,
        "total_query_meta": total_meta,
        "total_tool_call": sum(r["jumlah_tool_call"] for r in hasil),
        "kb_tool_dipanggil_llm": sum(1 for r in hasil if r["kb_tool_dipanggil_llm"]),
    }

    keluaran = {
        "skenario": (
            "C' - Vanna + KB rules-only (few-shot dibuang, tanpa verifier)" if (PAKAI_KB and TANPA_FEWSHOT)
            else "C - Vanna + KB custom tool (tanpa verifier)" if PAKAI_KB
            else "B' - kontrol tanpa KB di harness yang sama"
        ),
        "waktu_utc": datetime.now(timezone.utc).isoformat(),
        "branch": "feat/vanna-poc",
        "db": cfg_db["database"],
        "llm": {
            "model": os.getenv("POC_LLM_MODEL", "glm-5.3-flash-promo"),
            "base_url": os.getenv("POC_LLM_BASE_URL", "https://router.bynara.id/v1"),
            "temperature": 0.0,
            "max_tool_iterations": int(os.getenv("POC_MAX_ITER", "6")),
        },
        "verifier": "TIDAK DIPASANG",
        "kb": {
            "aktif": PAKAI_KB,
            "korpus_total": len(kb_context.KB_SEMUA),
            "maks_item_per_pertanyaan": kb_context.MAKS_ITEM_DEFAULT,
            "sumber": "automotive_thesaurus + global_knowledge_base + golden set (M6)",
            "ground_truth_diinjeksi": False,
            "few_shot_disertakan": PAKAI_KB and not TANPA_FEWSHOT,
        },
        "ringkasan": ringkasan,
        "pertanyaan": hasil,
    }
    DIR_HASIL.mkdir(parents=True, exist_ok=True)
    bawaan = (
        "hasil_C_kontrol_tanpa_kb.json" if not PAKAI_KB
        else "hasil_C_rules_only_tanpa_fewshot.json" if TANPA_FEWSHOT
        else "hasil_C_withkb.json"
    )
    berkas = DIR_HASIL / os.getenv("POC_OUT", bawaan)
    berkas.write_text(json.dumps(keluaran, ensure_ascii=False, indent=2), encoding="utf-8")

    print("=" * 78)
    print(f"RINGKASAN {'SKENARIO C (dengan KB)' if PAKAI_KB else 'KONTROL (tanpa KB)'}")
    print("=" * 78)
    print(f"menghasilkan SQL       : {ada_sql}/{len(hasil)}")
    print(f"sesuai domain v1 (asli): {sesuai_v1}/{len(hasil)}")
    print(f"sesuai domain v2 (KB)  : {sesuai_v2}/{len(hasil)}")
    print(f"jawaban cocok GT       : {cocok_jw}/{len(hasil)}")
    print(f"total query meta       : {total_meta}")
    print(f"durasi total/rata      : {total_durasi} s / {ringkasan['rata_durasi_s']} s")
    print(f"JSON hasil             : {berkas}")
    print("=" * 78)
    return 0 if ada_sql else 2


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    raise SystemExit(asyncio.run(main()))
