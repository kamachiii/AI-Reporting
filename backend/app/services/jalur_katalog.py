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


# Alat jawab tanpa SQL katalog yang ditahan di jalur katalog. respond_to_conversation ikut ditahan: bila hanya
# run_sql yang ditahan, model menjawab pertanyaan data sebagai klarifikasi/sapaan tanpa mencoba tanya_katalog
# (rancangan bagian 22).
# Jalur ini hanya dipilih untuk pertanyaan data, jadi satu-satunya jalan keluar tanpa data adalah pintu keluar
# eksplisit (`di_luar_cakupan` atau penyusun menyatakan di luar cakupan) yang tercatat di audit.
ALAT_DITAHAN = ("run_sql", "respond_to_conversation")


def dataset_cocok(teks: str, katalog: dict | None) -> set[str]:
    """Kode dataset yang istilah metriknya muncul di teks."""
    isi = _normal(teks)
    return {kode for kode, ds in (katalog or {}).items() if any(f" {t} " in isi for t in istilah_dataset(ds))}


def pilih_dataset(teks: str, katalog: dict | None) -> str | None:
    """Kode dataset bila istilah metrik di teks hanya milik satu dataset; selain itu None (jalur biasa)."""
    cocok = dataset_cocok(teks, katalog)
    return next(iter(cocok)) if len(cocok) == 1 else None


def dataset_sebelumnya(previous_result: dict | None, katalog: dict | None, dialect: str) -> str | None:
    """Satu-satunya dataset yang dibaca SQL hasil giliran sebelumnya, atau None."""
    from app.services.katalog_runtime import dataset_dibaca
    kode = {d["kode"] for t in (previous_result or {}).get("tabs") or []
            for d in dataset_dibaca(str(t.get("sql") or ""), katalog or {}, dialect)}
    return next(iter(kode)) if len(kode) == 1 else None


def _permintaan_data(spec: dict | None, ds: dict) -> bool:
    """Pertanyaan lanjutan meminta angka: menyebut periode, pengelompokan, atau baris yang dibuang dataset.
    Bacaan teks yang sama dengan yang dipakai `katalog_isian.lengkapi`, bukan pola baru."""
    from app.services.katalog_isian import baris_dibuang_diminta
    spec = spec or {}
    return bool(spec.get("periods") or spec.get("dimensions") or baris_dibuang_diminta(spec, ds))


def pilih_jalur(katalog: dict | None, spec: dict | None, pertanyaan: str | None,
                previous_result: dict | None, dialect: str) -> tuple[str | None, str | None]:
    """(kode dataset, asal) jalur katalog, atau (None, None) untuk jalur biasa.

    `istilah`: istilah metrik di pertanyaan hanya milik satu dataset. `lanjutan`: pertanyaan tidak menyebut istilah
    katalog apa pun, meminta angka, dan hasil giliran sebelumnya membaca tepat satu dataset ("Bagaimana dengan tahun
    2024?", "Kalau yang dibatalkan berapa?"): syarat wajib dataset itu tidak boleh hilang di giliran lanjutan.
    """
    teks = str((spec or {}).get("resolved_question") or pertanyaan or "")
    cocok = dataset_cocok(teks, katalog)
    if len(cocok) == 1:
        return next(iter(cocok)), "istilah"
    if not cocok and previous_result:
        kode = dataset_sebelumnya(previous_result, katalog, dialect)
        if kode and _permintaan_data(spec, katalog[kode]):
            return kode, "lanjutan"
    return None, None


def saring_skema(skema: list, katalog: dict | None, spec: dict | None, pertanyaan: str | None, timing: dict,
                 previous_result: dict | None = None) -> list:
    """Skema tool untuk model. Pada jalur katalog ALAT_DITAHAN ditahan sampai `katalog_tanya.buka_run_sql`."""
    from app.services import katalog_tanya
    from app.services.database_source import current_dialect
    if not katalog_tanya.aktif(katalog) or not any(s.name == katalog_tanya.NAMA_TOOL for s in skema):
        return skema
    kode, asal = pilih_jalur(katalog, spec, pertanyaan, previous_result, current_dialect())
    if kode is None:
        return skema
    # Dataset sudah dipilih aplikasi: pilihan metrik/dimensi hanya dari dataset itu, jadi isian lintas dataset
    # (dimensi atau metrik dataset lain) tidak bisa ditulis (rancangan bagian 23).
    sempit = katalog_tanya.skema_argumen({kode: katalog[kode]})
    tawaran = [s.model_copy(update={"parameters": sempit}) if s.name == katalog_tanya.NAMA_TOOL else s
               for s in skema if s.name not in ALAT_DITAHAN]
    daftar = DaftarAlat(tawaran, [s for s in skema if s.name in ALAT_DITAHAN])
    timing["jalur_dipilih"] = kode
    timing["jalur_asal"] = asal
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
