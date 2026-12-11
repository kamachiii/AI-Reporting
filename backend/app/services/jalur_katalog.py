"""Aplikasi memilih jalur sebelum model bekerja: pertanyaan yang istilah metriknya hanya ada di satu dataset katalog
dijawab lewat `tanya_katalog` dulu; `run_sql` baru ditawarkan setelah penyusun menyatakan permintaan di luar cakupan.

Audit 11 Des 2026 (135 permintaan): kelas tolakan yang berulang, yaitu syarat wajib terlupa, penjelajahan
information_schema, dan tebakan nama tabel, hampir semuanya terjadi saat model menulis SQL bebas untuk pertanyaan
yang tercakup satu dataset. Di jalur katalog model tidak bisa menulis SQL, jadi kelas itu tidak bisa terjadi.

Kosakata yang dicocokkan adalah nama dan sinonim metrik yang ditulis admin di katalog, bukan pola di kode: istilah
baru ditambahkan admin lewat katalog. Istilah yang cocok ke lebih dari satu dataset tidak memilih jalur.
"""
from __future__ import annotations

import re

_BUKAN_KATA = re.compile(r"[^0-9a-z]+")


def _normal(teks: str) -> str:
    return " " + _BUKAN_KATA.sub(" ", (teks or "").lower()).strip() + " "


def istilah_dataset(ds: dict) -> set[str]:
    """Nama dan sinonim metrik dataset, ternormalisasi."""
    hasil = set()
    for m in ds.get("metrik") or []:
        for t in [m.get("nama"), *(m.get("sinonim") or [])]:
            n = _normal(str(t or "")).strip()
            if n:
                hasil.add(n)
    return hasil


def pilih_dataset(teks: str, katalog: dict | None) -> str | None:
    """Kode dataset bila istilah metrik di teks hanya milik satu dataset; selain itu None (jalur biasa)."""
    isi = _normal(teks)
    cocok = {kode for kode, ds in (katalog or {}).items()
             if any(f" {t} " in isi for t in istilah_dataset(ds))}
    return next(iter(cocok)) if len(cocok) == 1 else None


def saring_skema(skema: list, katalog: dict | None, spec: dict | None, pertanyaan: str | None, timing: dict) -> list:
    """Skema tool untuk model. Pada jalur katalog run_sql ditahan sampai `buka_run_sql` dipanggil."""
    from app.services import katalog_tanya
    if not katalog_tanya.aktif(katalog) or not any(s.name == katalog_tanya.NAMA_TOOL for s in skema):
        return skema
    teks = str((spec or {}).get("resolved_question") or pertanyaan or "")
    kode = pilih_dataset(teks, katalog)
    if kode is None:
        return skema
    daftar = DaftarAlat([s for s in skema if s.name != "run_sql"], [s for s in skema if s.name == "run_sql"])
    timing["jalur_dipilih"] = kode
    timing["_daftar_alat"] = daftar
    return daftar


class DaftarAlat(list):
    """Skema tool yang dikirim ke model. Agen Vanna mengambil daftar ini sekali lalu memakainya di setiap putaran,
    jadi `buka` (dipanggil `katalog_tanya.buka_run_sql`) menambahkan run_sql untuk putaran berikutnya tanpa
    membangun ulang agen."""

    def __init__(self, awal, tertahan):
        super().__init__(awal)
        self.tertahan = list(tertahan)

    def buka(self) -> bool:
        if not self.tertahan:
            return False
        self.extend(self.tertahan)
        self.tertahan.clear()
        return True
