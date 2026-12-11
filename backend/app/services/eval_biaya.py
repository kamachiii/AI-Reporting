"""Biaya per run eval (panggilan AI, token, waktu) dibanding run sebelumnya dengan kasus yang sama.

Akurasi saja tidak menangkap regresi biaya: katalog runtime versi pertama (eval #1025/#1026, 9 Des 2026) tetap
14/15 tetapi panggilan AI per pertanyaan naik dari 1 ke 2 dan token dari ~23 ribu ke ~55 ribu. Modul ini
membandingkan rata-rata per kasus yang ada di kedua run, sehingga perubahan prompt, model, atau gerbang yang
menaikkan biaya terlihat di setiap run tanpa perlu dicari manual.
"""
from __future__ import annotations

import json

# Kenaikan rata-rata di atas ambang ini dilaporkan sebagai "naik". Variasi wajar antarputaran pada asap TST_01
# (#882-#1010, katalog mati) di bawah 15% untuk token dan panggilan AI.
BATAS_KENAIKAN_PERSEN = 25
UKURAN = (("panggilan_ai", "llm_calls"), ("token", "llm_tokens"), ("durasi_s", "durasi_s"))


def ukur_dari_audit(ai_json_filter) -> dict:
    """Panggilan AI, token, dan konfigurasi (status katalog, provider/model) dari ai_json_filter satu audit."""
    isi = json.loads(ai_json_filter) if isinstance(ai_json_filter, str) else (ai_json_filter or {})
    tahap = isi.get("stage_timing") or {}
    katalog = isi.get("katalog_runtime") or {}
    return {"llm_calls": int(tahap.get("llm_calls") or 0), "llm_tokens": int(tahap.get("llm_total_tokens") or 0),
            "konfigurasi": {"katalog": katalog.get("status") == "dimuat",
                            "model": f"{isi.get('provider') or '-'}/{isi.get('model') or '-'}",
                            # Nama model dari respons provider; run hanya dibanding dengan model sebenarnya yang sama.
                            **({"model_aktual": ", ".join(tahap["model_aktual"])}
                               if tahap.get("model_aktual") else {})}}


def konfigurasi_run(detail: list[dict]) -> dict | None:
    """Konfigurasi yang dipakai mayoritas kasus; None bila belum tercatat (run lama)."""
    nilai = [json.dumps(c["konfigurasi"], sort_keys=True) for c in detail or [] if c.get("konfigurasi")]
    return json.loads(max(set(nilai), key=nilai.count)) if nilai else None


def _angka(nilai) -> float | None:
    return float(nilai) if isinstance(nilai, (int, float)) and not isinstance(nilai, bool) else None


def ringkas_biaya(detail: list[dict], hanya_id: set | None = None) -> dict:
    """Rata-rata per kasus untuk tiap ukuran; kasus tanpa angka ukuran itu tidak dihitung."""
    kasus = [c for c in detail or [] if hanya_id is None or c.get("id") in hanya_id]
    hasil = {"kasus": len(kasus)}
    for nama, kunci in UKURAN:
        nilai = [v for v in (_angka(c.get(kunci)) for c in kasus) if v is not None]
        hasil[nama] = round(sum(nilai) / len(nilai), 2) if nilai else None
    return hasil


def banding_biaya(detail: list[dict], pembanding: list[dict] | None) -> dict:
    """Bandingkan biaya run ini dengan run pembanding pada kasus yang ada di keduanya."""
    if not pembanding:
        return {"status": "tanpa_pembanding", "sekarang": ringkas_biaya(detail)}
    sama = {c.get("id") for c in detail or []} & {c.get("id") for c in pembanding}
    sama.discard(None)
    if not sama:
        return {"status": "tanpa_pembanding", "sekarang": ringkas_biaya(detail)}
    sekarang, dulu = ringkas_biaya(detail, sama), ringkas_biaya(pembanding, sama)
    perubahan, naik = {}, []
    for nama, _ in UKURAN:
        if sekarang[nama] is None or not dulu[nama]:
            continue
        persen = round((sekarang[nama] - dulu[nama]) / dulu[nama] * 100)
        perubahan[nama] = persen
        if persen > BATAS_KENAIKAN_PERSEN:
            naik.append(nama)
    return {"status": "naik" if naik else "wajar", "kasus_sama": len(sama), "sekarang": sekarang,
            "pembanding": dulu, "perubahan_persen": perubahan, "naik": naik,
            "batas_persen": BATAS_KENAIKAN_PERSEN}


async def ambil_pembanding(pool, tenant_id: int, detail: list[dict], kecuali_run_id: int,
                           konfigurasi: dict | None = None) -> tuple:
    """Run sah terakhir sebelum run ini di tenant yang sama, dengan himpunan kasus dan konfigurasi sama.

    Konfigurasi = status katalog runtime + provider/model (`konfigurasi_run`). Tanpa syarat ini katalog nyala
    dibandingkan dengan katalog nyala sebelumnya, dan pergantian model di provider terbaca sebagai efek perubahan.

    Mengembalikan (run_id, detail) atau (None, None).
    """
    ids = sorted(c.get("id") for c in detail or [] if c.get("id") is not None)
    if not ids:
        return None, None
    baris = await pool.fetch(
        "SELECT id, detail FROM eval_runs WHERE tenant_id = $1 AND id < $2 AND total = $3 "
        "AND COALESCE(kesehatan, 'sah') IN ('sah', 'perhatian') ORDER BY id DESC LIMIT 50",
        tenant_id, kecuali_run_id, len(ids))
    konfigurasi = konfigurasi or konfigurasi_run(detail)
    for b in baris:
        isi = b["detail"]
        isi = json.loads(isi) if isinstance(isi, str) else (isi or [])
        # Run tanpa konfigurasi tercatat tidak dipakai: tidak bisa dipastikan setara (mis. katalog nyala vs mati).
        if konfigurasi is not None and konfigurasi_run(isi) != konfigurasi:
            continue
        if sorted(c.get("id") for c in isi if c.get("id") is not None) == ids:
            return b["id"], isi
    return None, None


async def laporan_biaya(pool, tenant_id: int, detail: list[dict], run_id: int) -> list[str]:
    """Baris laporan: konfigurasi run, biaya vs run setara, dan (bila katalog nyala) vs katalog mati model sama."""
    konfigurasi = konfigurasi_run(detail)
    baris = [] if konfigurasi is None else [
        f"konfigurasi: katalog {'nyala' if konfigurasi['katalog'] else 'mati'}, model {konfigurasi['model']}"
        + (f" (sebenarnya {konfigurasi['model_aktual']})" if konfigurasi.get("model_aktual") else "")]
    run, pembanding = await ambil_pembanding(pool, tenant_id, detail, run_id)
    baris += teks_banding(banding_biaya(detail, pembanding), run)
    if konfigurasi and konfigurasi["katalog"]:
        run, pembanding = await ambil_pembanding(pool, tenant_id, detail, run_id, {**konfigurasi, "katalog": False})
        if pembanding:
            baris += [t.replace("biaya vs run", "biaya vs katalog MATI run", 1)
                      for t in teks_banding(banding_biaya(detail, pembanding), run)]
    return baris


def teks_banding(banding: dict, run_pembanding) -> list[str]:
    """Baris laporan untuk skrip eval."""
    if banding["status"] == "tanpa_pembanding":
        return ["biaya: belum ada run pembanding dengan kasus dan konfigurasi (katalog, model) yang sama"]
    label = {"panggilan_ai": "panggilan AI", "token": "token", "durasi_s": "detik"}
    rincian = ", ".join(
        f"{label[n]} {banding['pembanding'][n]} -> {banding['sekarang'][n]} ({p:+d}%)"
        for n, p in banding["perubahan_persen"].items())
    baris = [f"biaya vs run #{run_pembanding} ({banding['kasus_sama']} kasus sama): {rincian}"]
    if banding["status"] == "naik":
        baris.append(f"PERINGATAN BIAYA: {', '.join(label[n] for n in banding['naik'])} naik lebih dari "
                     f"{banding['batas_persen']}% per pertanyaan. Periksa sebelum perubahan ini dinyalakan.")
    return baris
