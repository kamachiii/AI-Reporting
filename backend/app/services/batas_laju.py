"""Batas laju bersama (review 3.9, keputusan K6: Redis dipertahankan untuk ini).

Penghitung disimpan di Redis supaya beberapa worker berbagi batas yang sama. Bila Redis tidak dapat
dipakai, pemanggil jatuh ke penghitung memori per proses (perilaku lama) dan peristiwa dicatat; batas
laju tidak boleh mematikan chat atau login.

`RATE_LIMIT_BACKEND=memory` memaksa penghitung memori (dipakai tes supaya tidak menyentuh Redis lokal).
"""
from __future__ import annotations

import ipaddress
import logging
import time

from app.core.config import settings

logger = logging.getLogger(__name__)


class RedisTidakTersedia(RuntimeError):
    pass


def pakai_redis() -> bool:
    return settings.rate_limit_backend == "redis"


async def _klien():
    from app.core.database import get_redis
    try:
        return await get_redis()
    except Exception as error:
        raise RedisTidakTersedia(type(error).__name__) from error


def _kunci(nama: str, jendela: int) -> str:
    # Jendela tetap: semua worker memakai kunci yang sama untuk rentang waktu yang sama.
    return f"rl:{nama}:{int(time.time() // jendela)}"


async def tambah(nama: str, jendela: int) -> int:
    """Tambah satu hitungan dan kembalikan jumlah dalam jendela ini (atomik di Redis)."""
    try:
        klien = await _klien()
        kunci = _kunci(nama, jendela)
        pipa = klien.pipeline(transaction=True)
        pipa.incr(kunci)
        pipa.expire(kunci, jendela * 2)
        jumlah, _ = await pipa.execute()
        return int(jumlah)
    except RedisTidakTersedia:
        raise
    except Exception as error:
        raise RedisTidakTersedia(type(error).__name__) from error


async def jumlah(nama: str, jendela: int) -> int:
    try:
        klien = await _klien()
        return int(await klien.get(_kunci(nama, jendela)) or 0)
    except RedisTidakTersedia:
        raise
    except Exception as error:
        raise RedisTidakTersedia(type(error).__name__) from error


async def hapus(nama: str, jendela: int) -> None:
    try:
        klien = await _klien()
        await klien.delete(_kunci(nama, jendela))
    except RedisTidakTersedia:
        raise
    except Exception as error:
        raise RedisTidakTersedia(type(error).__name__) from error


def _jaringan_tepercaya() -> list:
    hasil = []
    for bagian in (settings.trusted_proxy_ips or "").split(","):
        bagian = bagian.strip()
        if not bagian:
            continue
        try:
            hasil.append(ipaddress.ip_network(bagian, strict=False))
        except ValueError:
            logger.warning("TRUSTED_PROXY_IPS berisi nilai tidak valid: %r", bagian)
    return hasil


def _tepercaya(ip: str, jaringan: list) -> bool:
    try:
        alamat = ipaddress.ip_address(ip)
    except ValueError:
        return False
    return any(alamat in net for net in jaringan)


def ip_klien(request) -> str:
    """IP klien untuk batas laju.

    `X-Forwarded-For` hanya dipercaya bila koneksi langsung berasal dari proxy di `TRUSTED_PROXY_IPS`.
    Rantai dibaca dari kanan dan alamat proxy tepercaya dilewati, jadi klien tidak bisa memalsukan IP
    dengan header sendiri, dan pengguna di balik proxy tidak berbagi satu IP (lockout massal).
    """
    langsung = request.client.host if request.client else "unknown"
    jaringan = _jaringan_tepercaya()
    if not jaringan or not _tepercaya(langsung, jaringan):
        return langsung
    rantai = [b.strip() for b in (request.headers.get("x-forwarded-for") or "").split(",") if b.strip()]
    for alamat in reversed(rantai):
        if not _tepercaya(alamat, jaringan):
            try:
                return str(ipaddress.ip_address(alamat))
            except ValueError:
                return langsung
    return langsung
