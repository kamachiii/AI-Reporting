"""Kontrak wajib untuk setiap penjaga (guard)/validator.

Tiga kasus berikut harus selalu terbukti saat penjaga diubah:

1. output **valid** → diterima;
2. output **salah** → ditolak;
3. output **tanpa bukti** yang cukup → ditolak.

Selain itu, keputusan penjaga (`decision`) dan pesan yang dilihat pengguna harus
sepakat: tidak boleh ada penolakan yang tetap menampilkan teks, dan tidak boleh ada
penerimaan yang menampilkan pesan penolakan.

Pemakaian ringkas::

    from contract_helpers import KontrakGuard

    kontrak = KontrakGuard(
        _ringkasan,                      # fungsi yang diuji; mengembalikan (teks, diagnostics)
        konteks={"previous": True},      # argumen dasar, boleh ditimpa per kasus
        bukti="previous",                # argumen pemicu bukti yang diuji pada kasus ke-3
    )

    def test_benar_diterima():
        kontrak.terima("komparasi berbukti", narasi=NARASI_BENAR)

    def test_salah_ditolak():
        kontrak.tolak("arah komparasi salah", narasi=NARASI_ARAH_SALAH)

    def test_tanpa_bukti_ditolak():
        kontrak.tolak_tanpa_bukti("tanpa hasil putaran sebelumnya", narasi=NARASI_BENAR)

Kasus tanpa bukti menjalankan fungsi yang sama tanpa argumen `bukti`, sehingga yang
diuji benar-benar penolakan karena bukti tidak ada — bukan karena narasinya berbeda.
Nama pada `bukti` harus merupakan parameter yang diterima fungsi terbungkus (mis.
sakelar `previous` yang lalu membuat pemanggil tidak menyertakan hasil putaran
sebelumnya), dan diisi `None` saat kasus ketiga dijalankan.
"""
from __future__ import annotations

from typing import Any, Callable, Iterable

# Narasi yang ditolak diganti kalimat netral yang menunjuk ke tabel (tanpa menyebut kegagalan).
PESAN_PENOLAKAN_BAWAAN = "ada di tabel"


class KontrakGuard:
    """Pembungkus tipis untuk menulis tiga kasus kontrak penjaga secara eksplisit."""

    def __init__(self, fungsi: Callable[..., Any], *,
                 konteks: dict | None = None,
                 bukti: str | Iterable[str] | None = None,
                 kunci_keputusan: str = "decision",
                 nilai_diterima: str = "accepted",
                 pesan_penolakan: str = PESAN_PENOLAKAN_BAWAAN) -> None:
        self.fungsi = fungsi
        self.konteks = dict(konteks or {})
        self.bukti = ([bukti] if isinstance(bukti, str) else list(bukti or []))
        self.kunci_keputusan = kunci_keputusan
        self.nilai_diterima = nilai_diterima
        self.pesan_penolakan = pesan_penolakan

    # -- eksekusi ---------------------------------------------------------
    def jalankan(self, **override: Any) -> tuple[str, dict]:
        argumen = {**self.konteks, **override}
        hasil = self.fungsi(**argumen)
        if isinstance(hasil, tuple) and len(hasil) == 2:
            return str(hasil[0] or ""), dict(hasil[1] or {})
        return str(hasil or ""), {}

    def _diterima(self, teks: str, diagnostics: dict) -> bool:
        keputusan = diagnostics.get(self.kunci_keputusan)
        if keputusan is None:
            return self.pesan_penolakan not in teks
        return keputusan == self.nilai_diterima

    def _periksa_kesepakatan(self, nama: str, teks: str, diagnostics: dict, diterima: bool) -> None:
        ada_pesan = self.pesan_penolakan in teks
        assert diterima or ada_pesan, (
            f"{nama}: penjaga menolak tetapi tidak ada pesan penolakan pada teks. "
            f"diagnostics={diagnostics}")
        assert not (diterima and ada_pesan), (
            f"{nama}: penjaga menerima tetapi teks masih berisi pesan penolakan. "
            f"diagnostics={diagnostics}")

    # -- tiga kasus wajib -------------------------------------------------
    def terima(self, nama: str, **override: Any) -> tuple[str, dict]:
        teks, diagnostics = self.jalankan(**override)
        diterima = self._diterima(teks, diagnostics)
        assert diterima, f"{nama}: seharusnya diterima, tetapi ditolak. diagnostics={diagnostics}"
        self._periksa_kesepakatan(nama, teks, diagnostics, True)
        return teks, diagnostics

    def tolak(self, nama: str, **override: Any) -> tuple[str, dict]:
        teks, diagnostics = self.jalankan(**override)
        assert not self._diterima(teks, diagnostics), (
            f"{nama}: seharusnya ditolak, tetapi diterima. diagnostics={diagnostics}")
        self._periksa_kesepakatan(nama, teks, diagnostics, False)
        return teks, diagnostics

    def tolak_tanpa_bukti(self, nama: str, **override: Any) -> tuple[str, dict]:
        assert self.bukti, (
            "tolak_tanpa_bukti membutuhkan daftar kunci bukti pada konstruktor KontrakGuard")
        argumen = {kunci: None for kunci in self.bukti}
        teks, diagnostics = self.jalankan(**{**override, **argumen})
        assert not self._diterima(teks, diagnostics), (
            f"{nama}: tanpa bukti {self.bukti} seharusnya ditolak, tetapi diterima. "
            f"diagnostics={diagnostics}")
        self._periksa_kesepakatan(nama, teks, diagnostics, False)
        return teks, diagnostics
