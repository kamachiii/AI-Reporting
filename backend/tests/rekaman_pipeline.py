"""Rekam dan putar ulang pipeline agent Vanna tanpa provider (review 3.13, TS L3).

Satu rekaman berisi, untuk setiap panggilan `vanna_agen.jalankan_satu` dalam satu kasus golden set:
- argumen panggilan (tanpa kredensial: password sumber dan API key tidak pernah disimpan);
- urutan respons model (`LlmResponse`) persis seperti diterima agent;
- setiap query ke tenant (fetch/fetchrow/fetchval/execute/prepare) beserta hasilnya;
- hasil akhir agent (status, SQL final, kolom, baris).

Saat diputar ulang, model diganti `LlmPutar` (mengembalikan respons rekaman sesuai urutan) dan pool tenant diganti
`PoolPutar` (mengembalikan hasil rekaman per teks SQL). Query yang tidak ada di rekaman langsung gagal, jadi tes
membuktikan pipeline menjalankan SQL yang sama persis dan menghasilkan baris yang sama tanpa provider maupun tenant.

Dipakai oleh `scripts/rekam_pipeline_golden.py` (merekam) dan `tests/test_pipeline_rekaman.py` (memutar ulang).
"""
from __future__ import annotations

import base64
import datetime as dt
import json
import re
import uuid
from contextlib import asynccontextmanager
from decimal import Decimal
from typing import Any

# ---------------------------------------------------------------------------
# Serialisasi nilai: tipe yang tidak dimiliki JSON diberi tanda supaya kembali ke tipe aslinya.
# ---------------------------------------------------------------------------


def enkode(nilai: Any) -> Any:
    if isinstance(nilai, bool) or nilai is None or isinstance(nilai, (int, float, str)):
        return nilai
    if isinstance(nilai, Decimal):
        return {"__t": "decimal", "v": str(nilai)}
    if isinstance(nilai, dt.datetime):
        return {"__t": "datetime", "v": nilai.isoformat()}
    if isinstance(nilai, dt.date):
        return {"__t": "date", "v": nilai.isoformat()}
    if isinstance(nilai, dt.time):
        return {"__t": "time", "v": nilai.isoformat()}
    if isinstance(nilai, dt.timedelta):
        return {"__t": "timedelta", "v": nilai.total_seconds()}
    if isinstance(nilai, uuid.UUID):
        return {"__t": "uuid", "v": str(nilai)}
    if isinstance(nilai, (bytes, bytearray, memoryview)):
        return {"__t": "bytes", "v": base64.b64encode(bytes(nilai)).decode()}
    if isinstance(nilai, dict):
        return {"__t": "dict", "v": [[enkode(k), enkode(v)] for k, v in nilai.items()]}
    if isinstance(nilai, (list, tuple, set)):
        return [enkode(v) for v in nilai]
    if hasattr(nilai, "keys") and hasattr(nilai, "values"):  # asyncpg.Record
        return {"__t": "record", "v": [[k, enkode(v)] for k, v in zip(nilai.keys(), nilai.values())]}
    return {"__t": "repr", "v": repr(nilai)}


def dekode(nilai: Any) -> Any:
    if isinstance(nilai, list):
        return [dekode(v) for v in nilai]
    if not isinstance(nilai, dict) or "__t" not in nilai:
        return nilai
    t, v = nilai["__t"], nilai["v"]
    if t == "decimal":
        return Decimal(v)
    if t == "datetime":
        return dt.datetime.fromisoformat(v)
    if t == "date":
        return dt.date.fromisoformat(v)
    if t == "time":
        return dt.time.fromisoformat(v)
    if t == "timedelta":
        return dt.timedelta(seconds=v)
    if t == "uuid":
        return uuid.UUID(v)
    if t == "bytes":
        return base64.b64decode(v)
    if t == "dict":
        return {dekode(k): dekode(x) for k, x in v}
    if t == "record":
        return RecordPutar([(k, dekode(x)) for k, x in v])
    return v


class RecordPutar(dict):
    """Pengganti asyncpg.Record: akses per nama kolom maupun per indeks, urutan kolom tetap."""

    def __init__(self, pasangan):
        super().__init__(pasangan)

    def __getitem__(self, kunci):
        if isinstance(kunci, int):
            return list(self.values())[kunci]
        return super().__getitem__(kunci)


def _kunci(op: str, sql: str, args) -> str:
    return json.dumps([op, " ".join(str(sql).split()), enkode(list(args))], ensure_ascii=False, sort_keys=True)


# ---------------------------------------------------------------------------
# Perekam tenant
# ---------------------------------------------------------------------------
class _TransaksiTerus:
    def __init__(self, asli):
        self._asli = asli

    async def __aenter__(self):
        await self._asli.__aenter__()
        return self

    async def __aexit__(self, *a):
        return await self._asli.__aexit__(*a)


class KoneksiRekam:
    def __init__(self, asli, catatan: list):
        self._asli, self._catatan = asli, catatan

    async def _jalan(self, op, sql, *args, **kw):
        hasil = await getattr(self._asli, op)(sql, *args, **kw)
        self._catatan.append({"op": op, "sql": sql, "args": enkode(list(args)), "hasil": enkode(hasil)})
        return hasil

    async def fetch(self, sql, *a, **kw):
        return await self._jalan("fetch", sql, *a, **kw)

    async def fetchrow(self, sql, *a, **kw):
        return await self._jalan("fetchrow", sql, *a, **kw)

    async def fetchval(self, sql, *a, **kw):
        return await self._jalan("fetchval", sql, *a, **kw)

    async def execute(self, sql, *a, **kw):
        return await self._jalan("execute", sql, *a, **kw)

    async def prepare(self, sql, *a, **kw):
        stmt = await self._asli.prepare(sql, *a, **kw)
        nama = [atr.name for atr in stmt.get_attributes()]
        self._catatan.append({"op": "prepare", "sql": sql, "args": [], "hasil": nama})
        return stmt

    def transaction(self, *a, **kw):
        return _TransaksiTerus(self._asli.transaction(*a, **kw))

    def __getattr__(self, nama):
        return getattr(self._asli, nama)


class _AmbilRekam:
    """Hasil `pool.acquire()`: bisa di-await (lalu `release`) maupun dipakai sebagai `async with`."""

    def __init__(self, pool):
        self._pool = pool
        self._ctx = None

    def __await__(self):
        async def ambil():
            return KoneksiRekam(await self._pool._asli.acquire(), self._pool.catatan)
        return ambil().__await__()

    async def __aenter__(self):
        self._ctx = self._pool._asli.acquire()
        return KoneksiRekam(await self._ctx.__aenter__(), self._pool.catatan)

    async def __aexit__(self, *a):
        return await self._ctx.__aexit__(*a)


class PoolRekam:
    def __init__(self, asli):
        self._asli = asli
        self.catatan: list[dict] = []

    def acquire(self, *a, **kw):
        return _AmbilRekam(self)

    async def release(self, conn, *a, **kw):
        asli = conn._asli if isinstance(conn, KoneksiRekam) else conn
        return await self._asli.release(asli, *a, **kw)

    def __getattr__(self, nama):
        return getattr(self._asli, nama)


# ---------------------------------------------------------------------------
# Pemutar tenant
# ---------------------------------------------------------------------------
class QueryTidakTerekam(AssertionError):
    pass


class _AtributPutar:
    def __init__(self, nama):
        self.name = nama


class _PernyataanPutar:
    def __init__(self, nama):
        self._nama = nama

    def get_attributes(self):
        return [_AtributPutar(n) for n in self._nama]


class _TransaksiPutar:
    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False


class KoneksiPutar:
    def __init__(self, peta: dict):
        self._peta = peta
        self.dipakai: list[str] = []

    def _ambil(self, op, sql, args):
        kunci = _kunci(op, sql, args)
        if kunci not in self._peta:
            raise QueryTidakTerekam(f"{op} tidak ada di rekaman: {' '.join(str(sql).split())[:300]}")
        self.dipakai.append(kunci)
        return dekode(self._peta[kunci])

    async def fetch(self, sql, *a, **kw):
        return self._ambil("fetch", sql, a)

    async def fetchrow(self, sql, *a, **kw):
        return self._ambil("fetchrow", sql, a)

    async def fetchval(self, sql, *a, **kw):
        return self._ambil("fetchval", sql, a)

    async def execute(self, sql, *a, **kw):
        return self._ambil("execute", sql, a)

    async def prepare(self, sql, *a, **kw):
        return _PernyataanPutar(self._ambil("prepare", sql, ()))

    def transaction(self, *a, **kw):
        return _TransaksiPutar()

    def is_closed(self):
        return False


class PoolPutar:
    def __init__(self, catatan: list[dict]):
        self.peta = {}
        for c in catatan:
            self.peta[_kunci(c["op"], c["sql"], dekode(c["args"]))] = c["hasil"]
        self.koneksi = KoneksiPutar(self.peta)

    def acquire(self, *a, **kw):
        pool = self

        class _Ambil:
            def __await__(self):
                async def ambil():
                    return pool.koneksi
                return ambil().__await__()

            async def __aenter__(self):
                return pool.koneksi

            async def __aexit__(self, *a):
                return False
        return _Ambil()

    async def release(self, conn, *a, **kw):
        return None

    @asynccontextmanager
    async def _konteks(self):
        yield self.koneksi


# ---------------------------------------------------------------------------
# Model: rekam dan putar
# ---------------------------------------------------------------------------
def _layanan_dasar():
    from vanna.core.llm import LlmService
    return LlmService


def buat_llm_rekam(asli, respons: list):
    LlmService = _layanan_dasar()

    class LlmRekam(LlmService):
        _native_async = True

        async def send_request(self, request):
            from app.services.agen.vanna_agen import panggil_llm_vanna_nonblocking
            hasil = await panggil_llm_vanna_nonblocking(asli, request)
            respons.append(hasil.model_dump(mode="json"))
            return hasil

        async def stream_request(self, request):
            raise NotImplementedError("Agent platform memakai stream_responses=False")
            yield  # pragma: no cover

        async def validate_tools(self, tools):
            return await asli.validate_tools(tools)

    return LlmRekam()


class ResponsModelHabis(AssertionError):
    pass


_ID_HASIL = re.compile(r"r_[0-9a-f]{32}")


def _petakan_id_hasil(respons: dict, request, peta: dict) -> dict:
    """ID hasil (`r_<uuid4>`) dibuat acak per eksekusi, jadi rujukan model ke hasil rekaman diganti ke ID hasil
    putar ulang yang terlihat di request, berpasangan menurut urutan kemunculan."""
    teks = json.dumps(respons, ensure_ascii=False)
    rekaman = [i for i in dict.fromkeys(_ID_HASIL.findall(teks)) if i not in peta]
    if rekaman:
        terlihat = list(dict.fromkeys(_ID_HASIL.findall(request.model_dump_json())))
        bebas = [i for i in terlihat if i not in peta.values()]
        for lama, baru in zip(rekaman, bebas):
            peta[lama] = baru
    if not peta:
        return respons
    return json.loads(_ID_HASIL.sub(lambda m: peta.get(m.group(0), m.group(0)), teks))


def buat_llm_putar(respons: list):
    from vanna.core.llm import LlmResponse
    LlmService = _layanan_dasar()
    antrean = list(respons)
    peta_id: dict = {}

    class LlmPutar(LlmService):
        _native_async = True
        dipanggil = 0

        async def send_request(self, request):
            if not antrean:
                raise ResponsModelHabis("Agent meminta respons model melebihi rekaman.")
            LlmPutar.dipanggil += 1
            return LlmResponse.model_validate(_petakan_id_hasil(antrean.pop(0), request, peta_id))

        async def stream_request(self, request):
            raise NotImplementedError
            yield  # pragma: no cover

        async def validate_tools(self, tools):
            return []

    layanan = LlmPutar()
    layanan.sisa = antrean
    return layanan


# ---------------------------------------------------------------------------
# Ringkasan hasil agent yang dibandingkan antara rekaman dan putar ulang.
# ---------------------------------------------------------------------------
KUNCI_HASIL = ("status", "sql_final", "sql_final_kolom", "sql_final_baris", "sql_final_n_baris",
               "jumlah_lolos_verifier", "jumlah_ditolak_verifier", "jumlah_sql_dieksekusi")


def ringkas_hasil(hasil: dict) -> dict:
    return {k: enkode(hasil.get(k)) for k in KUNCI_HASIL}
