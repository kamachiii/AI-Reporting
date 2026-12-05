"""Kamus nama tunggal (Fase 1.2): nama kanonik di kode aplikasi -> nama fisik sumber.

Kode aplikasi (definisi resmi, kebijakan transaksi valid, koreksi KB, katalog) menulis nama kanonik huruf kecil
seperti `untt_penjualan.retur`. Sumber case-sensitive (ClickHouse, MySQL dengan tabel berhuruf campuran) memakai
`UntT_Penjualan.Retur`. Lookup langsung `schema['tables'][nama]` diam-diam gagal di sana dan aturan berhenti berlaku
(uji manual LCL_CH_02, 2026-12-05). Semua lookup nama kanonik lewat modul ini.

Aturan resolusi: nama persis lebih dulu; bila tidak ada, cocok tanpa membedakan huruf asal kandidatnya tunggal.
Nama yang bentrok (mis. `retur` dan `Retur` di tabel yang sama) tanpa pasangan persis ditolak (None), tidak
ditebak. Kamus ini hanya untuk nama yang ditulis aplikasi; SQL tulisan model tetap diperiksa verifier keamanan
dengan aturan huruf sumbernya.
"""
from __future__ import annotations

import re

_RUJUKAN = re.compile(r"\b([A-Za-z_]\w*)(?:\.([A-Za-z_]\w*))?\b")


def _kunci(nama) -> str:
    return str(nama).casefold()


class KamusNama:
    def __init__(self, tabel: dict | None):
        self._info = dict(tabel or {})
        self._tabel: dict[str, set[str]] = {}
        self._kolom: dict[str, dict[str, set[str]]] = {}
        self._kolom_persis: dict[str, set[str]] = {}
        for nama, info in self._info.items():
            nama = str(nama)
            self._tabel.setdefault(_kunci(nama), set()).add(nama)
            kolom = [str(c.get("name")) for c in (info or {}).get("columns") or [] if c.get("name")]
            self._kolom_persis[nama] = set(kolom)
            peta: dict[str, set[str]] = {}
            for k in kolom:
                peta.setdefault(_kunci(k), set()).add(k)
            self._kolom[nama] = peta

    def tabel(self, nama) -> str | None:
        """Nama fisik tabel untuk nama kanonik, atau None bila tidak ada/ambigu."""
        if not isinstance(nama, str) or not nama:
            return None
        if nama in self._kolom_persis:
            return nama
        kandidat = self._tabel.get(_kunci(nama), set())
        return next(iter(kandidat)) if len(kandidat) == 1 else None

    def kolom(self, tabel, nama) -> str | None:
        """Nama fisik kolom pada tabel (nama tabel kanonik atau fisik), atau None bila tidak ada/ambigu."""
        fisik = self.tabel(tabel)
        if fisik is None or not isinstance(nama, str) or not nama:
            return None
        if nama in self._kolom_persis[fisik]:
            return nama
        kandidat = self._kolom[fisik].get(_kunci(nama), set())
        return next(iter(kandidat)) if len(kandidat) == 1 else None

    def punya(self, tabel, *kolom) -> bool:
        """True bila tabel ada dan semua kolom kanonik terpetakan tunggal."""
        return self.tabel(tabel) is not None and all(self.kolom(tabel, k) is not None for k in kolom)

    def kolom_tabel(self, tabel) -> set[str]:
        fisik = self.tabel(tabel)
        return set(self._kolom_persis[fisik]) if fisik else set()

    def info(self, tabel) -> dict | None:
        fisik = self.tabel(tabel)
        return self._info.get(fisik) if fisik else None

    def fisikkan(self, teks: str) -> str:
        """Ganti rujukan `tabel` dan `tabel.kolom` kanonik di teks dengan nama fisik.

        Kata yang bukan nama tabel dibiarkan; rujukan kolom yang tidak terpetakan dibiarkan apa adanya supaya
        pemeriksa teks (mis. `safe` di konteks prompt) tetap menolaknya.
        """
        def ganti(m):
            tabel, kolom = m.group(1), m.group(2)
            fisik = self.tabel(tabel)
            if fisik is None:
                return m.group(0)
            if kolom is None:
                return fisik
            kolom_fisik = self.kolom(fisik, kolom)
            return f"{fisik}.{kolom_fisik or kolom}"
        return _RUJUKAN.sub(ganti, str(teks))


def kamus_nama(skema: dict | None) -> KamusNama:
    """Kamus untuk skema `{tables: {...}}` atau peta tabel langsung.

    Tidak di-cache: membangunnya linear terhadap jumlah kolom, sedangkan cache per identitas objek bisa basi bila
    skema diubah di tempat.
    """
    tabel = (skema or {}).get("tables")
    return KamusNama(tabel if isinstance(tabel, dict) else skema)
