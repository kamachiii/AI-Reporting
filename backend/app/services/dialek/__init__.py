"""Paket dialek (K3): satu kelas per engine sumber.

Modul aplikasi bertanya ke profil (`dialek(engine).kutip(...)`, `.satu_database`, `.rencana_xml`, ...) alih-alih
membandingkan nama engine. Menambah engine berarti menambah satu kelas di sini, bukan mencari cabang di banyak modul.
"""
from app.services.dialek.clickhouse import ClickHouse
from app.services.dialek.dasar import Dialek
from app.services.dialek.mysql import MariaDB, MySQL
from app.services.dialek.postgres import PostgreSQL
from app.services.dialek.sqlserver import SqlServer

DIALEK: dict[str, Dialek] = {d.kode: d for d in (PostgreSQL(), MySQL(), MariaDB(), SqlServer(), ClickHouse())}


def dialek(engine: str) -> Dialek:
    """Profil engine. Untuk sumber aktif permintaan ini pakai `current_source().profil`."""
    try:
        return DIALEK[engine]
    except KeyError:
        raise ValueError(f'Engine sumber tidak dikenal: {engine}') from None


def dialek_longgar(engine) -> Dialek:
    """Seperti `dialek`, tetapi engine tak dikenal mendapat profil dasar (kutip ANSI, tanpa aturan khusus).
    Dipakai jalur yang sebelumnya menerima nama engine apa pun: pembungkus galat dan kutip identifier."""
    return DIALEK.get(engine) or _DASAR


_DASAR = Dialek()


def dari_sqlglot(nama: str) -> Dialek:
    """Profil pertama dengan nama dialek sqlglot ini (MySQL dan MariaDB berbagi `mysql`)."""
    for d in DIALEK.values():
        if d.sqlglot == nama:
            return d
    raise ValueError(f'Dialek SQL tidak dikenal: {nama}')


__all__ = ['DIALEK', 'Dialek', 'dialek', 'dialek_longgar', 'dari_sqlglot']
