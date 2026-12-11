"""Isian `tanya_katalog` dilengkapi dari maksud yang dibaca deterministik dari teks pertanyaan.

Model memilih dataset dan metrik; hal yang sudah pasti dari kata-kata pengguna tidak diserahkan ke model:

- batas ranking ("Bulan apa ... tertinggi" = 1, "3 bulan ... tertinggi" = 3), arah urut, dan metrik yang diurutkan
  bila hanya satu;
- dimensi waktu yang ditanyakan ("bulan apa" = dimensi bulan, "tahun berapa" = dimensi tahun);
- periode tahun yang disebut ("tahun 2025", "antara 2019 sampai 2025") bila model tidak mengisi awal/akhirnya.

Hanya isian yang kosong yang dilengkapi, kecuali batas ranking: angka dari teks menggantikan angka model (run #1176:
model mengisi 7 atau 12 untuk "tahun berapa ... tertinggi"). Rentang bulan dan perbandingan beberapa tahun tidak
disentuh karena bentuknya tidak tunggal. Setiap perubahan dicatat agar terlihat di audit.
"""
from __future__ import annotations

import re

_BULAN = ("januari|februari|maret|april|mei|juni|juli|agustus|september|oktober|november|desember|"
          "jan|feb|mar|apr|jun|jul|agu|agt|sep|okt|nov|des")
_TANYA_WAKTU = {
    "bulan": re.compile(r"\bbulan\s+(?:apa|berapa|mana)\b(?!\s+saja)", re.I),
    "tahun": re.compile(r"\btahun\s+(?:apa|berapa|mana)\b(?!\s+saja)", re.I),
}
_TERBUKA = re.compile(r"\b(?:sejak|setelah|sebelum|sampai|hingga|s/d|s\.d\.|terakhir|ytd)\b", re.I)
_RENTANG = re.compile(r"\b(?:antara|dari)\s+(20\d{2})\s+(?:sampai|hingga|s/d|s\.d\.|-|dan)\s+(20\d{2})\b", re.I)


def lengkapi(args, spec: dict | None, maks_dimensi: int):
    """(args baru, catatan perubahan). `args` adalah TanyaKatalogArgs; tidak diubah di tempat."""
    teks = str((spec or {}).get("resolved_question") or (spec or {}).get("original_question") or "")
    if not teks:
        return args, []
    ubah: dict = {}
    catatan: list[str] = []
    dimensi = [d.strip().lower() for d in args.dimensi]

    # "per tahun"/"per bulan" (result_shape_guard.requested_group_dimensions): run #1191 kasus 79, model mengirim
    # urut tanpa dimensi empat kali. Dimensi non-waktu tidak diisi: namanya bergantung pada dimensi dataset.
    for kode, nama in (("year", "tahun"), ("month", "bulan")):
        if kode in ((spec or {}).get("dimensions") or []) and nama not in dimensi and len(dimensi) < maks_dimensi:
            dimensi.append(nama)
            catatan.append(f"dimensi +{nama}")
    jumlah = (spec or {}).get("jumlah_ranking_teks")  # vanna_context.requested_count atas teks pertanyaan
    if jumlah:
        for nama, pola in _TANYA_WAKTU.items():
            if pola.search(teks) and nama not in dimensi and len(dimensi) < maks_dimensi:
                dimensi.append(nama)
                catatan.append(f"dimensi +{nama}")
        if args.batas != jumlah:
            ubah["batas"] = jumlah
            catatan.append(f"batas {args.batas} -> {jumlah}")
        # Superlatif di teks memeringkat ukuran, bukan kolom waktu: urut "bulan" pada "bulan apa ... paling
        # sedikit" (run #1210 kasus 81) diganti metrik satu-satunya.
        if len(args.metrik) == 1 and (args.urut or "").strip().lower() != args.metrik[0].lower():
            ubah["urut"] = args.metrik[0]
            catatan.append(f"urut {args.urut} -> {args.metrik[0]}")
        arah = ((spec or {}).get("ranking") or {}).get("direction")
        if arah in {"asc", "desc"} and args.menurun != (arah == "desc"):
            ubah["menurun"] = arah == "desc"
            catatan.append(f"menurun {arah == 'desc'}")

    if dimensi != [d.strip().lower() for d in args.dimensi]:
        ubah["dimensi"] = dimensi
    # Filter "tahun = 2025" (run #1210 kasus 27) adalah periode; penyusun hanya menerima filter dimensi dataset.
    sisa, tahun = [], []
    for f in args.filter:
        if f.dimensi.strip().lower() == "tahun" and all(str(v).isdigit() for v in f.nilai):
            tahun += [int(v) for v in f.nilai]
        else:
            sisa.append(f)
    if tahun and args.dari is None and args.sampai is None and not args.periode:
        tahun = sorted(set(tahun))
        if tahun == list(range(tahun[0], tahun[-1] + 1)):
            ubah.update(filter=sisa, dari=f"{tahun[0]}-01-01", sampai=f"{tahun[-1] + 1}-01-01")
        else:
            ubah.update(filter=sisa, periode=[{"dari": f"{y}-01-01", "sampai": f"{y + 1}-01-01"} for y in tahun])
        catatan.append(f"filter tahun -> periode {', '.join(map(str, tahun))}")
        return args.model_validate({**args.model_dump(), **ubah}), catatan
    # Perbandingan periode tak bersebelahan ("Januari 2024 dengan Januari 2025", "2021 vs 2023"): asap #1233
    # kasus 84, model mengisi satu rentang Januari 2024 - Februari 2025 yang menggabungkan 13 bulan.
    banding = _periode_banding(teks, spec or {})
    if banding and not args.periode:
        ubah.update(periode=[{"dari": a, "sampai": b} for a, b in banding], dari=None, sampai=None)
        catatan.append("periode banding " + ", ".join(a for a, _ in banding)
                       + (f" (menggantikan {args.dari} - {args.sampai})" if args.dari or args.sampai else ""))
        return args.model_validate({**args.model_dump(), **ubah}), catatan
    # Model sudah mengisi periode: rentang dari teks akan bertabrakan dengannya ("bukan keduanya").
    dari, sampai = _periode(teks, spec or {}) if not args.periode else (None, None)
    if dari and args.dari is None:
        ubah["dari"] = dari
        catatan.append(f"dari {dari}")
    if sampai and args.sampai is None:
        ubah["sampai"] = sampai
        catatan.append(f"sampai {sampai}")
    return (args.model_validate({**args.model_dump(), **ubah}) if ubah else args), catatan


_NAMA_BULAN = ("januari", "februari", "maret", "april", "mei", "juni", "juli", "agustus", "september", "oktober",
               "november", "desember")
_BULAN_TAHUN = re.compile(r"\b(" + "|".join(_NAMA_BULAN) + r")\b(?:\s+(20\d{2}))?|\b(20\d{2})\b", re.I)
_BANDING = re.compile(r"\b(?:bandingkan|perbandingan(?:nya)?|membandingkan|komparasi|vs|versus|dibandingkan|"
                      r"dibanding|berbanding|selisih)\b", re.I)


def _periode_banding(teks: str, spec: dict) -> list[tuple[str, str]] | None:
    """Periode yang dibandingkan bila teks menyebut dua atau lebih bulan/tahun yang tidak bersebelahan."""
    if not _BANDING.search(teks) or _TERBUKA.search(teks):
        return None
    bulan: list[list] = []  # [nomor bulan, tahun | None]
    tahun_saja: list[int] = []
    for m in _BULAN_TAHUN.finditer(teks):
        if m[1]:
            bulan.append([_NAMA_BULAN.index(m[1].lower()) + 1, int(m[2]) if m[2] else None])
            if m[2]:
                for b in bulan:  # "Maret dan Juni 2025": tahun berlaku untuk bulan sebelumnya yang belum bertahun
                    if b[1] is None:
                        b[1] = int(m[2])
        elif bulan and bulan[-1][1] is None:
            for b in bulan:  # "Maret dan Juni 2025": tahun berlaku untuk bulan sebelumnya yang belum bertahun
                if b[1] is None:
                    b[1] = int(m[3])
        else:
            tahun_saja.append(int(m[3]))
    if bulan:
        if any(t is None for _, t in bulan) or tahun_saja:
            return None
        unik = sorted({(t, b) for b, t in bulan})
        if len(unik) < 2:
            return None
        return [(f"{t}-{b:02d}-01", f"{t + b // 12}-{b % 12 + 1:02d}-01") for t, b in unik]
    tahun = sorted(set(tahun_saja))
    if len(tahun) < 2 or tahun == list(range(tahun[0], tahun[-1] + 1)):
        return None  # tahun bersebelahan cukup satu rentang dengan dimensi tahun
    return [(f"{y}-01-01", f"{y + 1}-01-01") for y in tahun]


def _periode(teks: str, spec: dict) -> tuple[str | None, str | None]:
    """Awal (inklusif) dan akhir (eksklusif) dari tahun yang disebut, hanya bila bentuknya tunggal."""
    if re.search(rf"\b(?:{_BULAN})\b", teks, re.I) or spec.get("month_window"):
        return None, None
    if len(spec.get("comparison_periods") or []) > 1:
        return None, None
    rentang = _RENTANG.search(teks)
    if rentang:
        awal, akhir = sorted(int(x) for x in rentang.groups())
        return f"{awal}-01-01", f"{akhir + 1}-01-01"
    tahun = set(re.findall(r"\b(20\d{2})\b", teks))
    if _TERBUKA.search(teks):
        return None, None  # "sejak 2020", "sampai 2024", "s/d 2025": batasnya bukan satu tahun penuh
    if len(tahun) == 1:
        y = int(tahun.pop())
        return f"{y}-01-01", f"{y + 1}-01-01"
    return None, None


_PENYANGKAL = re.compile(r"\b(?:tanpa|selain|kecuali|bukan|tidak|non)\s+(?:\w+\s+){0,2}$", re.I)


def baris_dibuang_diminta(spec: dict | None, ds: dict | None) -> str | None:
    """Kolom syarat wajib yang barisnya justru ditanyakan ("yang dibatalkan", "unit diretur"), atau None.

    Asap #1233: "Berapa jumlah work order servis yang dibatalkan" dijawab lewat tanya_katalog dengan populasi sah
    (tidak batal), jadi angkanya salah. "tanpa/selain yang batal" tetap populasi sah.
    """
    teks = str((spec or {}).get("resolved_question") or (spec or {}).get("original_question") or "")
    if not teks or not ds:
        return None
    for f in ds.get("filter_wajib") or []:
        kolom = str(f.get("kolom") or "").lower()
        if len(kolom) < 4:
            continue
        for m in re.finditer(rf"\b\w*{re.escape(kolom)}\w*\b", teks, re.I):
            if not _PENYANGKAL.search(teks[:m.start()]):
                return kolom
    return None
