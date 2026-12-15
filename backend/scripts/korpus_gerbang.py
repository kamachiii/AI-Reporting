"""Korpus SQL gerbang: ukur gerbang makna verifier tanpa memanggil model.

Gerbang makna (transaksi valid, bentuk hasil, kontrak SQL) deterministik, jadi perubahannya bisa
diuji pada SQL yang pernah ditulis model, bukan dengan menyuruh model menulis ulang.

  bangun  Ambil kandidat SQL dari audit cabang (tabel anak `audit_sql_percobaan`, tab ''). Kandidat yang
          pertanyaannya ada di golden set diberi label benar/salah: SQL kandidat dan SQL acuan
          dijalankan baca-saja (timeout 10 detik) lalu barisnya dibandingkan seperti eval.
          Hasil ke poc_vanna/_artefak/korpus_gerbang_<cabang>.json (diabaikan git).
  ukur    Putar ulang `periksa_makna_sql` terhadap korpus, offline (tanpa model, tanpa database).
          Laporan: SQL benar yang ditolak (penolakan palsu), SQL salah yang ditolak, SQL salah
          yang lolos, per alasan gerbang. --simpan/--banding membandingkan dua versi kode.

Contoh:
    .venv/Scripts/python.exe scripts/korpus_gerbang.py bangun --cabang TST_01 --akun tester01 --hari 60
    .venv/Scripts/python.exe scripts/korpus_gerbang.py ukur --cabang TST_01 --simpan sebelum.json
    .venv/Scripts/python.exe scripts/korpus_gerbang.py ukur --cabang TST_01 --banding sebelum.json
"""
from __future__ import annotations

import argparse
import asyncio
import json
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

ARTEFAK = Path(__file__).resolve().parents[1] / "poc_vanna" / "_artefak"


def _berkas(cabang: str) -> Path:
    return ARTEFAK / f"korpus_gerbang_{cabang}.json"


def _norm_tanya(teks: str) -> str:
    return " ".join(str(teks or "").lower().split())


def kunci_alasan(alasan: str) -> str:
    """Kelompok alasan penolakan: angka dan nama alias diratakan supaya alasan sejenis terhitung satu."""
    teks = re.sub(r"\d+", "N", str(alasan or ""))
    return " ".join(teks.split())[:90]


# SQL dataset virtual (`katalog_definisi.susun_sql_dataset`) yang dulu disisipkan aplikasi untuk `FROM <kode dataset>`.
# Jalur itu dihapus 9 Des 2026 (commit 359225e); kandidatnya bukan lagi SQL yang bisa ditulis model, dan gerbang
# periode tidak membaca filter di dalam subquery itu (12 penolakan palsu di korpus lama).
_JALUR_EKSPANSI = re.compile(r"FROM\s+\(\s*SELECT\s+\*\s+FROM\s+\(\s*SELECT\s+\w+\.\w+\s+AS\s+\w+", re.I)


def jalur_lama(sql: str) -> bool:
    return bool(_JALUR_EKSPANSI.search(sql or ""))


def acuan_tak_membedakan(baris: list) -> bool:
    """Hasil acuan kosong atau satu baris berisi nol/NULL saja (mis. tahun 2030 tanpa data).

    SQL kandidat yang cocok dengan hasil seperti itu belum tentu benar: filter batal atau dasar tanggal apa pun
    menghasilkan nol yang sama (11 penolakan "palsu" di korpus lama). Label menjadi `tak_terbedakan`.
    """
    if not baris:
        return True
    return len(baris) == 1 and all(v is None or (isinstance(v, (int, float)) and not isinstance(v, bool) and v == 0)
                                   or (isinstance(v, str) and v.strip() in {"0", "0.0", "0.00"})
                                   for v in (baris[0].values() if isinstance(baris[0], dict) else baris[0]))


def kandidat_dari_audit(baris: list[dict]) -> list[dict]:
    """Kandidat SQL unik (pertanyaan + SQL) dari baris audit; SQL meta, kosong, dan jalur lama dilewati."""
    hasil, terlihat = [], set()
    for b in baris:
        j = b["ai_json_filter"]
        j = json.loads(j) if isinstance(j, str) else (j or {})
        konteks_audit = j.get("request_context")
        for a in j.get("sql_attempts") or []:
            sql = str(a.get("sql") or "").strip()
            if not sql or a.get("meta") or jalur_lama(sql):
                continue
            kunci = (_norm_tanya(b["prompt_text"]), " ".join(sql.split()))
            if kunci in terlihat:
                continue
            terlihat.add(kunci)
            hasil.append({
                "audit_id": b["id"], "pertanyaan": b["prompt_text"],
                "request_context": a.get("request_context") or konteks_audit,
                "sql": sql, "sql_model": a.get("sql_model"),
                "ok_asli": bool(a.get("ok")), "gate_asli": a.get("gate") or "",
                "alasan_asli": a.get("reason") or "", "label": None,
            })
    return hasil


# Percobaan SQL tingkat log (tab '') dari tabel anak, urut `indeks`: `elemen` adalah elemen `sql_attempts` aslinya.
# `NOT p.tunggal` membuang baris sintetis dari `generated_sql` (log tanpa `sql_attempts`), jadi daftarnya sama dengan
# larik `ai_json_filter.sql_attempts` yang dulu dibaca (elemen bukan objek tidak punya baris anak, dan dulu pun
# tidak menghasilkan kandidat). `request_context` tingkat log tetap dari JSON.
_DARI_PERCOBAAN_LOG = "FROM audit_sql_percobaan p WHERE p.audit_id = a.id AND p.tab = '' AND NOT p.tunggal"
SQL_BARIS_AUDIT = (
    "SELECT a.id, a.prompt_text, a.ai_json_filter->'request_context' AS request_context, "
    f"(SELECT jsonb_agg(p.elemen ORDER BY p.indeks) {_DARI_PERCOBAAN_LOG}) AS sql_attempts "
    "FROM audit_logs a WHERE a.branch_code = $1 "
    "AND ($2::int IS NULL OR a.created_at > now() - make_interval(days => $2)) "
    f"AND EXISTS (SELECT 1 {_DARI_PERCOBAAN_LOG}) "
    "ORDER BY CASE WHEN $3::boolean THEN -a.id ELSE a.id END")


def _json_atau_none(nilai):
    return json.loads(nilai) if isinstance(nilai, str) else nilai


async def ambil_baris_audit(pool, cabang: str, hari: int | None = None, *, terbaru_dulu: bool = False) -> list[dict]:
    """Baris audit cabang yang punya percobaan SQL, dalam bentuk masukan `kandidat_dari_audit`."""
    baris = await pool.fetch(SQL_BARIS_AUDIT, cabang, hari, terbaru_dulu)
    return [{"id": b["id"], "prompt_text": b["prompt_text"],
             "ai_json_filter": {"request_context": _json_atau_none(b["request_context"]),
                                "sql_attempts": _json_atau_none(b["sql_attempts"]) or []}}
            for b in baris]


async def bangun(cabang: str, akun: str, hari: int, maks: int | None) -> int:
    from app.core.database import get_core_pool
    from app.services.chat_pipeline import resolve_tenant
    from app.services.eval_runner import (
        _baris_respons, _eksekusi_bandingkan, ambil_pengguna_eval, baca_sql_harapan_blok, hasil_cocok,
    )
    from app.services.sql_guard import verify_sql
    from app.services.tenant_pool import get_tenant_pool_manager
    from app.services.vanna_engine import _sc_berperan

    pool = await get_core_pool()
    user_id = await pool.fetchval("SELECT id FROM users WHERE username = $1", akun)
    if user_id is None:
        print(f"akun '{akun}' tidak ditemukan")
        return 1
    tester = await ambil_pengguna_eval(pool, user_id, cabang)
    tenant = await resolve_tenant(pool, cabang)
    schema, kb_forbidden, *_ = await _sc_berperan(pool, tenant, tester)

    kasus = {}
    for r in await pool.fetch(
            "SELECT id, pertanyaan, sql_harapan, sql_harapan_blok FROM eval_cases "
            "WHERE tenant_id = $1 AND aktif AND COALESCE(jenis_harapan, 'data') = 'data'", tenant["tenant_id"]):
        if r["sql_harapan"] and not baca_sql_harapan_blok(r["sql_harapan_blok"]):
            kasus[_norm_tanya(r["pertanyaan"])] = dict(r)

    items = kandidat_dari_audit(await ambil_baris_audit(pool, cabang, hari, terbaru_dulu=True))
    if maks:
        items = items[:maks]

    manajer = get_tenant_pool_manager()
    tpool = await manajer.get_pool(tenant)
    acuan: dict[int, tuple] = {}

    async def jalankan(sql):
        conn = await tpool.acquire()
        try:
            return await _eksekusi_bandingkan(conn, sql)
        finally:
            await tpool.release(conn)

    berlabel = 0
    for it in items:
        c = kasus.get(_norm_tanya(it["pertanyaan"]))
        if not c:
            continue
        it["case_id"] = c["id"]
        try:
            if c["id"] not in acuan:
                v = verify_sql(c["sql_harapan"], schema, kb_forbidden=kb_forbidden)
                acuan[c["id"]] = (v["detail"]["final_sql"], (await jalankan(v["detail"]["final_sql"]))[1]) \
                    if v["ok"] else None
            if acuan[c["id"]] is None:
                continue
            sql_acuan, baris_acuan = acuan[c["id"]]
            v = verify_sql(it["sql"], schema, kb_forbidden=kb_forbidden)
            if not v["ok"]:
                it["label"] = "tidak_aman"
                it["alasan_label"] = f"{v['gate']}: {str(v['reason'])[:120]}"
            else:
                _kol, baris_hasil = await jalankan(v["detail"]["final_sql"])
                cocok = hasil_cocok(_baris_respons(baris_hasil), baris_acuan, sql_acuan)
                it["label"] = ("tak_terbedakan" if cocok and acuan_tak_membedakan(baris_acuan)
                               else "benar" if cocok else "salah")
        except Exception as e:  # SQL kandidat yang gagal dijalankan bukan jawaban benar
            it["label"] = "galat"
            it["alasan_label"] = type(e).__name__
        berlabel += it["label"] is not None

    kebijakan_katalog = tanggal_katalog = None
    try:
        from app.services.agen.vanna_agen import _kebijakan_status_katalog
        from app.services.katalog_runtime import muat_katalog_runtime
        from app.services.database_source import current_dialect
        katalog = await muat_katalog_runtime(pool, tenant.get("db_connection_id"), schema.get("tables") or {},
                                             current_dialect())
        kebijakan_katalog = _kebijakan_status_katalog(katalog)
        from app.services.kebijakan_tanggal import dari_katalog
        tanggal_katalog = dari_katalog(katalog)
    except Exception as e:  # katalog opsional; korpus tetap berguna tanpa kebijakan katalog
        print(f"kebijakan katalog tidak dimuat: {type(e).__name__}")

    ARTEFAK.mkdir(parents=True, exist_ok=True)
    data = {"cabang": cabang, "dibuat": datetime.now().isoformat(timespec="seconds"), "hari": hari,
            "skema": {"tables": schema.get("tables") or {}},
            "kebijakan_katalog": {k: list(v) for k, v in (kebijakan_katalog or {}).items()} or None,
            "tanggal_katalog": tanggal_katalog,
            "items": items}
    _berkas(cabang).write_text(json.dumps(data, ensure_ascii=False, default=str), encoding="utf-8")
    label = Counter(it["label"] or "tanpa_label" for it in items)
    print(f"korpus: {len(items)} kandidat dari {len(baris)} audit; berlabel {berlabel}: {dict(label)}")
    print(f"disimpan: {_berkas(cabang)}")
    return 0


def putar_ulang(data: dict, kebijakan: str = "cadangan") -> list[dict]:
    """Keputusan gerbang makna saat ini untuk tiap kandidat: {'ok', 'alasan'}."""
    from app.services.agen.vanna_agen import periksa_makna_sql
    pol = tgl = None
    if kebijakan == "katalog" and data.get("kebijakan_katalog"):
        pol = {k: tuple(v) for k, v in data["kebijakan_katalog"].items()}
        tgl = data.get("tanggal_katalog")
    hasil = []
    for it in data["items"]:
        try:
            r = periksa_makna_sql(it["sql"], it["pertanyaan"], it.get("request_context"), data["skema"],
                                  kebijakan_status=pol, kebijakan_tgl=tgl)
        except Exception as e:  # gerbang yang meledak di produksi = tolak (fail-closed)
            r = {"ok": False, "reason": f"galat gerbang: {type(e).__name__}"}
        hasil.append({"ok": r is None, "alasan": "" if r is None else str(r.get("reason") or "")})
    return hasil


def ringkas(data: dict, keputusan: list[dict]) -> dict:
    from app.services.mutu_pesan_gerbang import bisa_ditindaklanjuti
    stat = Counter()
    per_alasan = defaultdict(Counter)
    buram = Counter()
    for it, k in zip(data["items"], keputusan):
        if not k["ok"] and not bisa_ditindaklanjuti(k["alasan"], it["sql"], it["pertanyaan"]):
            buram[kunci_alasan(k["alasan"])] += 1
        label = it.get("label")
        if label not in {"benar", "salah"}:
            stat["tanpa_label_" + ("lolos" if k["ok"] else "ditolak")] += 1
            continue
        kel = {("benar", True): "benar_lolos", ("benar", False): "tolak_palsu",
               ("salah", True): "salah_lolos", ("salah", False): "tolak_benar"}[(label, k["ok"])]
        stat[kel] += 1
        if not k["ok"]:
            per_alasan[kunci_alasan(k["alasan"])][kel] += 1
    return {"stat": stat, "per_alasan": per_alasan, "buram": buram}


def ukur(cabang: str, kebijakan: str, simpan: str | None, banding: str | None, rinci: int) -> int:
    berkas = _berkas(cabang)
    if not berkas.exists():
        print(f"korpus belum ada: jalankan 'bangun' dulu ({berkas})")
        return 1
    data = json.loads(berkas.read_text(encoding="utf-8"))
    keputusan = putar_ulang(data, kebijakan)
    r = ringkas(data, keputusan)
    s = r["stat"]
    print(f"korpus {cabang} ({data['dibuat']}, {len(data['items'])} kandidat), kebijakan {kebijakan}")
    print(f"  berlabel: benar lolos {s['benar_lolos']}, PENOLAKAN PALSU {s['tolak_palsu']}, "
          f"salah ditolak {s['tolak_benar']}, salah lolos {s['salah_lolos']}")
    print(f"  tanpa label: lolos {s['tanpa_label_lolos']}, ditolak {s['tanpa_label_ditolak']}")
    print("\nper alasan penolakan (palsu / benar):")
    urut = sorted(r["per_alasan"].items(), key=lambda kv: (-kv[1]["tolak_palsu"], -kv[1]["tolak_benar"]))
    for alasan, c in urut[:rinci]:
        print(f"  {c['tolak_palsu']:>4} / {c['tolak_benar']:<4} {alasan}")
    # Tolakan yang tidak menyebut subjek konkret atau perbaikan (app/services/mutu_pesan_gerbang.py).
    print(f"\npesan tolakan yang tidak bisa ditindaklanjuti: {sum(r['buram'].values())}")
    for alasan, n in r["buram"].most_common(rinci):
        print(f"  {n:>4}  {alasan}")
    if simpan:
        Path(simpan).write_text(json.dumps(keputusan, ensure_ascii=False), encoding="utf-8")
        print(f"\nkeputusan disimpan: {simpan}")
    if banding:
        lama = json.loads(Path(banding).read_text(encoding="utf-8"))
        if len(lama) != len(keputusan):
            print("\nberkas banding dari korpus lain (jumlah kandidat berbeda)")
            return 1
        berubah = [(it, a, b) for it, a, b in zip(data["items"], lama, keputusan) if a["ok"] != b["ok"]]
        hitung = Counter((it.get("label") or "tanpa_label", "kini_lolos" if b["ok"] else "kini_ditolak")
                         for it, a, b in berubah)
        print(f"\nkeputusan berubah: {len(berubah)} {dict(hitung)}")
        for it, a, b in berubah[:rinci]:
            arah = "kini lolos" if b["ok"] else f"kini ditolak: {b['alasan'][:80]}"
            print(f"  [{it.get('label') or '-'}] #{it['audit_id']} {it['pertanyaan'][:60]} -> {arah}")
    return 0


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="perintah", required=True)
    b = sub.add_parser("bangun")
    b.add_argument("--cabang", default="TST_01")
    b.add_argument("--akun", default="tester01")
    b.add_argument("--hari", type=int, default=60)
    b.add_argument("--maks", type=int, default=None)
    u = sub.add_parser("ukur")
    u.add_argument("--cabang", default="TST_01")
    u.add_argument("--kebijakan", choices=["cadangan", "katalog"], default="cadangan")
    u.add_argument("--simpan")
    u.add_argument("--banding")
    u.add_argument("--rinci", type=int, default=25)
    a = p.parse_args()
    if a.perintah == "bangun":
        return asyncio.run(bangun(a.cabang, a.akun, a.hari, a.maks))
    return ukur(a.cabang, a.kebijakan, a.simpan, a.banding, a.rinci)


if __name__ == "__main__":
    raise SystemExit(main())
