"""Jawaban disusun aplikasi dari hasil `tanya_katalog`, tanpa panggilan model kedua.

SQL `tanya_katalog` disusun aplikasi, jadi bentuk hasilnya diketahui pasti dari isiannya: dimensi waktu, metrik
(nama dan satuan dari katalog), urutan, batas, dan periode. Kalimat jawaban dibuat dari baris hasil itu saja:
tanpa angka turunan, tanpa klaim di luar baris.

Run #1191 (10 Des 2026): untuk "Bulan apa omzet penjualan unit tertinggi pada tahun 2025?" hasil pertama sudah
benar (LIMIT 1), tetapi jawaban cepat yang ada hanya menerima hasil tanpa GROUP BY. Model dipanggil lagi, menulis
query pendukung yang ditolak, lalu memilih rujukan yang salah. Dengan jawaban dari isian, giliran selesai di hasil
yang benar.

Cakupan sengaja sempit: dimensi hanya tahun/bulan (dimensi dataset lain berupa kode, butuh nama dari master),
paling banyak `MAKS_BARIS` baris, dan seluruh baris hasil harus tersedia. Di luar itu None, dan jalur lama berlaku.
"""
from __future__ import annotations

import hashlib
import re
from decimal import Decimal, InvalidOperation

from app.services.jawaban_natural import BULAN, rapikan_angka
from app.services.sql_guard import MAX_LIMIT

MAKS_BARIS = 24
_FRASA_DIBUANG = {"batal": "yang dibatalkan", "retur": "yang diretur"}
_KUNCI = "_hasil_tanya_katalog"


def _sql_kunci(sql: str) -> str:
    return re.sub(r"\s+", " ", sql or "").strip().rstrip(";").casefold()


def catat(timing: dict, sql: str, args, katalog: dict) -> None:
    """Simpan isian dan metadata metrik untuk SQL yang disusun tanya_katalog (dipanggil saat pengalihan)."""
    ds = (katalog or {}).get(args.dataset) or {}
    metrik = {m["kode"]: {"nama": m.get("nama") or m["kode"], "satuan": m.get("satuan")}
              for m in ds.get("metrik") or [] if m.get("kode") in args.metrik}
    timing.setdefault(_KUNCI, {})[_sql_kunci(sql)] = {"args": args.model_dump(), "metrik": metrik}
    timing.setdefault("tanya_katalog_sql", []).append(_sidik(sql))


def _sidik(sql: str) -> str:
    kunci = re.sub(rf" limit {MAX_LIMIT}$", "", _sql_kunci(sql))  # batas tampilan verifier
    return hashlib.sha256(kunci.encode()).hexdigest()[:16]


def jalur_jawaban(generated_sql: str | None, stage_timing: dict | None) -> str | None:
    """Jalur SQL jawaban untuk audit admin: `katalog` bila SQL final disusun tanya_katalog, selain itu
    `di_luar_katalog`. None tanpa SQL (percakapan, gagal sebelum SQL). Tidak ditampilkan ke pengguna."""
    if not (generated_sql or "").strip():
        return None
    disusun = set((stage_timing or {}).get("tanya_katalog_sql") or [])
    bagian = [s for s in re.split(r"\n\s*\n", generated_sql) if s.strip()]
    return "katalog" if disusun and all(_sidik(s) in disusun for s in bagian) else "di_luar_katalog"


def _angka(nilai, satuan) -> str | None:
    if isinstance(nilai, bool) or nilai is None:
        return None
    try:
        angka = Decimal(str(nilai))
    except (InvalidOperation, ValueError):
        return None
    if not angka.is_finite():
        return None
    teks = f"{angka.normalize():,f}".replace(",", "_").replace(".", ",").replace("_", ".")
    teks, _ = rapikan_angka(teks)
    if satuan == "rupiah":
        return f"Rp {teks}"
    if satuan == "unit":
        return f"{teks} unit"
    return teks


def _periode(args: dict) -> str:
    dari, sampai = args.get("dari"), args.get("sampai")
    awal = re.fullmatch(r"(\d{4})-01-01", dari or "")
    akhir = re.fullmatch(r"(\d{4})-01-01", sampai or "")
    if awal and akhir:
        y1, y2 = int(awal[1]), int(akhir[1]) - 1
        if y1 == y2:
            return f" pada tahun {y1}"
        if y1 < y2:
            return f" pada tahun {y1}–{y2}"
    if dari and sampai:
        return f" pada periode {dari} hingga sebelum {sampai}"
    if dari:
        return f" sejak {dari}"
    if sampai:
        return f" sebelum {sampai}"
    return ""


def _label(baris: dict, kolom_waktu: list[str]) -> str | None:
    tahun, bulan = baris.get("tahun"), baris.get("bulan")
    try:
        if "bulan" in kolom_waktu:
            b = int(Decimal(str(bulan)))
            if not 1 <= b <= 12:
                return None
            return f"{BULAN[b - 1]} {int(Decimal(str(tahun)))}" if "tahun" in kolom_waktu else BULAN[b - 1]
        return str(int(Decimal(str(tahun))))
    except (InvalidOperation, ValueError, TypeError):
        return None


def dari_hasil(timing: dict, hasil: dict | None) -> str | None:
    """Kalimat jawaban untuk hasil terpilih bila hasil itu dari tanya_katalog dan bentuknya tercakup; selain itu None."""
    if not hasil or hasil.get("meta"):
        return None
    tercatat = timing.get(_KUNCI) or {}
    kunci = _sql_kunci(hasil.get("sql") or "")
    jejak = tercatat.get(kunci)
    if jejak is None:
        # Verifier menambah batas tampilan (`LIMIT 500`) pada SQL tanpa batas; SQL itulah yang dieksekusi.
        # Diterima hanya bila isian tidak membatasi dan hasilnya tidak terpotong oleh batas tampilan.
        cap = re.fullmatch(rf"(.*) limit {MAX_LIMIT}", kunci)
        jejak = tercatat.get(cap[1]) if cap else None
        if jejak is None or jejak["args"].get("batas") or (hasil.get("n_baris") or 0) >= MAX_LIMIT:
            return None
    args, metrik = jejak["args"], jejak["metrik"]
    kolom = [str(k) for k in hasil.get("kolom") or []]
    kolom_waktu = [k for k in kolom if k in {"tahun", "bulan"}]
    kode_metrik = [k for k in args.get("metrik") or [] if k in metrik]
    akhiran = "".join(f"_{k.strip().lower()}" for k in args.get("kebalikan") or [])  # katalog_tanya.alias_metrik
    if akhiran:
        metrik = {k + akhiran: {**v, "nama": f"{v['nama']} {_FRASA_DIBUANG.get(akhiran[1:], 'dengan ' + akhiran[1:])}"}
                  for k, v in metrik.items()}
        kode_metrik = [k + akhiran for k in kode_metrik]
        urut_isian = args.get("urut")
        args = {**args, "urut": urut_isian + akhiran if urut_isian and urut_isian + akhiran in metrik else urut_isian}
    if (not kolom_waktu or set(kolom) != set(kolom_waktu) | set(kode_metrik)
            or len(kode_metrik) != len(jejak["args"].get("metrik") or [])):
        return None  # dimensi non-waktu, atau kolom hasil tidak cocok dengan isian
    baris = hasil.get("baris")
    if baris is None:
        baris = hasil.get("cuplikan") or []
    n = hasil.get("n_baris")
    if not baris or n != len(baris) or n > MAKS_BARIS or not all(isinstance(b, dict) for b in baris):
        return None

    # Perbandingan bulan beda tahun dikelompokkan per tahun; label baris memakai bulan periodenya ("Januari 2024").
    label_tahun = {}
    if kolom_waktu == ["tahun"]:
        for p in args.get("periode") or []:
            a, b = p["dari"], p["sampai"]
            if a.endswith("-01") and b.endswith("-01") and a[:4] == b[:4] and int(b[5:7]) == int(a[5:7]) + 1 \
                    or a[5:] == "12-01" and b == f"{int(a[:4]) + 1}-01-01":
                label_tahun[a[:4]] = f"{BULAN[int(a[5:7]) - 1]} {a[:4]}"
    rincian = []
    for b in baris:
        label = _label(b, kolom_waktu)
        label = label_tahun.get(label, label)
        nilai = [(metrik[k]["nama"], _angka(b.get(k), metrik[k]["satuan"])) for k in kode_metrik]
        if label is None or any(v is None for _, v in nilai):
            return None
        rincian.append((label, ", ".join(f"{nama.lower()} {v}" for nama, v in nilai)))

    satuan_waktu = "bulan" if "bulan" in kolom_waktu else "tahun"
    periode = _periode(args)
    urut, batas = args.get("urut"), args.get("batas")
    if urut in metrik and batas:
        arah = "tertinggi" if args.get("menurun", True) else "terendah"
        ukuran = metrik[urut]["nama"].lower()
        if len(rincian) == 1:
            label, nilai = rincian[0]
            return f"{satuan_waktu.capitalize()} dengan {ukuran} {arah}{periode} adalah {label}: {nilai}."
        kepala = f"{len(rincian)} {satuan_waktu} dengan {ukuran} {arah}{periode}:"
        return kepala + "".join(f"\n{i}. {label}: {nilai}" for i, (label, nilai) in enumerate(rincian, 1))
    if batas or (urut and urut not in metrik and urut not in kolom_waktu):
        return None  # batas tanpa urutan metrik: biarkan jalur lama
    nama = " dan ".join(metrik[k]["nama"].lower() for k in kode_metrik)
    kepala = (f"Perbandingan {nama}" if args.get("periode")
              else f"{nama[:1].upper()}{nama[1:]} per {satuan_waktu}{periode}")
    if urut in metrik:
        kepala += f", diurutkan dari {metrik[urut]['nama'].lower()} " + (
            "tertinggi" if args.get("menurun", True) else "terendah")
    kepala += ":"
    return kepala + "".join(f"\n- {label}: {nilai}" for label, nilai in rincian)
