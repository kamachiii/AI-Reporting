"""Kolom tanggal bisnis per tabel transaksi untuk gerbang makna (fase 5, 10 Des 2026).

Katalog (kolom tanggal dataset bersumber satu tabel) menjadi sumber untuk tabel yang dicakupnya; kamus
`TANGGAL_CADANGAN` dipakai bila katalog tidak dimuat atau tidak mencakup tabelnya. Kebijakan aktif dipasang lewat
`cakupan()` di sekitar pemeriksaan gerbang, sehingga fungsi gerbang tidak perlu menerima parameter baru.
"""
from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar

TANGGAL_CADANGAN = {"untt_pembelian": "tglinvoice", "srvt_wo": "tanggal", "srvt_faktur": "tanggal"}

_aktif: ContextVar[dict | None] = ContextVar("kebijakan_tanggal", default=None)


def dari_katalog(katalog_runtime: dict | None) -> dict[str, str] | None:
    """{tabel huruf kecil: kolom tanggal huruf kecil}; None bila katalog tidak dimuat (pakai cadangan).

    Tabel yang dicakup beberapa dataset dengan kolom tanggal berbeda dilewati (tetap cadangan), karena gerbang
    tidak bisa memilih salah satunya tanpa membaca pertanyaan.
    """
    if not katalog_runtime:
        return None
    calon: dict[str, set[str]] = {}
    for ds in katalog_runtime.values():
        sumber = ds.get("tabel_sumber") or []
        kolom = ds.get("kolom_tanggal")
        if len(sumber) != 1 or not kolom:
            continue
        fisik = (ds.get("kolom_fisik") or {}).get(kolom, kolom)
        calon.setdefault(str(sumber[0]).lower(), set()).add(str(fisik).split(".")[-1].lower())
    return {tabel: next(iter(k)) for tabel, k in calon.items() if len(k) == 1}


@contextmanager
def cakupan(kebijakan: dict[str, str] | None):
    token = _aktif.set(kebijakan)
    try:
        yield
    finally:
        _aktif.reset(token)


def kolom_tanggal(tabel: str) -> str:
    """Kolom tanggal bisnis `tabel` menurut kebijakan aktif, lalu cadangan; '' bila tidak diketahui."""
    tabel = str(tabel or "").lower()
    return (_aktif.get() or {}).get(tabel) or TANGGAL_CADANGAN.get(tabel, "")
