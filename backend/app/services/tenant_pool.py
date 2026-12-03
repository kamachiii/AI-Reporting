"""F2.4 — Tenant Pool Manager: interface TUNGGAL koneksi ke DB tenant.

Desain v1 §5: pool asyncpg per `db_connection_id`, LRU maks 8 tenant, BUKAN
connect-per-query (membuat koneksi baru per query menghabiskan waktu ~100 ms
dan menghantam DB tenant saat trafik naik).

Aturan pemakaian (wajib):
- Semua koneksi ke tenant DB HARUS lewat `TenantPoolManager.get_pool()` —
  tidak ada asyncpg.connect/create_pool langsung ke tenant di kode lain.
- Kredensial di `db_connections.db_password` tersimpan terenkripsi Fernet
  (dienkripsi saat onboarding tenant oleh router admin) — didekripsi di sini
  SEBELUM dibuatkan pool, tidak pernah di-log.
- Pool dibuat dengan min_size=0 agar tidak menahan koneksi idle ke DB tenant
  yang mungkin hanya sesekali dipakai; max_size=10 cukup untuk beberapa
  kueri paralel — chat hanya memakai 1 koneksi dalam satu waktu sehingga
  batas ini aman baginya (min_size=0: koneksi hanya dibuka saat dibutuhkan).
- Siklus hidup: LRU evict saat jumlah pool > `max_pools`; pool yang idle
  melebihi `idle_timeout_seconds` ditutup lazily saat get_pool berikutnya
  (tanpa background task — cukup untuk single-instance dev/PKL).
- Rotasi kredensial tenant perlu `close_all()` (cache dikunci per id, bukan
  per isi kredensial — keputusan sederhana v1).

Pengujian: `connector` di-inject sehingga test tidak butuh DB nyata
(lihat tests/test_tenant_pool.py).
"""
import asyncio
import logging
import time
from collections import OrderedDict
from typing import Any

import asyncpg

from app.core.config import settings
from app.core.security import decrypt_credential
from app.services.database_source import SourceConfig, source_fingerprint

logger = logging.getLogger(__name__)

# Batas default (v1 §5): LRU tenant & pool per tenant — disetel via ENV
DEFAULT_MAX_POOLS = settings.tenant_max_pools
DEFAULT_POOL_MAX_SIZE = settings.tenant_pool_max_size
DEFAULT_IDLE_TIMEOUT_SECONDS = settings.tenant_idle_timeout_seconds



def opsi_ssl_postgres(source: SourceConfig):
    """Opsi ssl asyncpg dari tls_mode. Selalu diterapkan, termasuk untuk connection_options kosong.

    Dulu opsi kosong dilewati sehingga asyncpg memakai 'prefer': TLS tanpa verifikasi sertifikat dan
    turun diam-diam ke plaintext bila server tidak mendukung TLS. Default model sekarang 'verify'.
    """
    mode = source.connection_options.tls_mode
    if mode == 'verify':
        import ssl
        return ssl.create_default_context(cafile=source.connection_options.ca_file)
    return 'require' if mode == 'require' else False

class TenantPoolError(Exception):
    """Kegagalan menyediakan pool tenant (kredensial/is_active/dekripsi)."""


async def _buat_pool_asyncpg(*, host, port, database, user, password, max_size, **options):
    """Connector default — satu-satunya tempat create_pool ke tenant DB."""
    return await asyncpg.create_pool(
        host=host, port=port, database=database, user=user, password=password,
        min_size=0, max_size=max_size, **options)


class TenantPoolManager:
    """Cache pool asyncpg per db_connection_id dengan kebijakan LRU."""

    def __init__(self, *, max_pools: int = DEFAULT_MAX_POOLS,
                 pool_max_size: int = DEFAULT_POOL_MAX_SIZE,
                 idle_timeout_seconds: float = DEFAULT_IDLE_TIMEOUT_SECONDS,
                 connector=None, batas_tunggu_tutup_detik: float = 5.0):
        if max_pools < 1:
            raise ValueError("max_pools minimal 1")
        self._max_pools = max_pools
        self._pool_max_size = pool_max_size
        self._idle_timeout = idle_timeout_seconds
        self._connector = connector or _buat_pool_asyncpg
        # OrderedDict: urutan = LRU (paling akhir = paling baru dipakai)
        self._pools: OrderedDict[int, dict] = OrderedDict()
        self._lock = asyncio.Lock()
        self._kunci_buat: dict[Any, asyncio.Lock] = {}
        self._penutupan_latar: set[asyncio.Future] = set()
        self._batas_tunggu_tutup = batas_tunggu_tutup_detik

    # ------------------------------------------------------------------
    # API utama
    # ------------------------------------------------------------------
    async def get_pool(self, db_conn_row) -> Any:
        """Ambil pool untuk satu baris `db_connections` (buat bila belum ada).

        Args:
            db_conn_row: baris/dict berisi minimal
                {db_host, db_port, db_name, db_username, db_password} plus
                kunci id: 'id' (baris db_connections) ATAU
                'db_connection_id' (baris join tenants+db_connections ala
                chat_pipeline) — keduanya diterima karena ini interface
                tunggal pemanggil lintas modul. Boleh asyncpg Record.

        Returns:
            Pool asyncpg (atau apapun yang dikembalikan connector ter-inject).

        Raises:
            TenantPoolError: baris tidak lengkap, koneksi/tidak aktif,
                kredensial gagal didekripsi, atau connector gagal.
        """
        row = dict(db_conn_row)
        SourceConfig(**row)  # unknown engines never silently use PostgreSQL
        cid = row.get("id", row.get("db_connection_id"))
        if cid is None:
            raise TenantPoolError(
                "db_connection tanpa 'id'/'db_connection_id' — tidak bisa di-cache")
        if row.get("is_active", True) is False:
            raise TenantPoolError(f"db_connection {cid} tidak aktif")

        fingerprint = source_fingerprint({**row, 'db_password': self._dekripsi_password(row)})
        # Review 3.8: lock global hanya menjaga dict cache. Membuat pool (koneksi jaringan) dan
        # menutup pool (menunggu koneksi dikembalikan) berjalan di luar lock global, supaya
        # tenant yang lambat atau koneksinya bocor tidak memblokir get_pool tenant lain.
        tutup: list = []
        try:
            async with self._lock:
                pool = self._ambil_cache(cid, fingerprint, tutup)
                if pool is not None:
                    return pool
                kunci = self._kunci_buat.setdefault(cid, asyncio.Lock())
            async with kunci:  # satu pembuatan per sumber, sumber lain tetap jalan
                async with self._lock:
                    pool = self._ambil_cache(cid, fingerprint, tutup)
                    if pool is not None:
                        return pool
                pool = await self._buat_pool(row, cid)
                async with self._lock:
                    lama = self._pools.pop(cid, None)
                    if lama is not None:
                        tutup.append((cid, lama))
                    self._pools[cid] = {"pool": pool, "terakhir": time.monotonic(), 'fingerprint': fingerprint}
                    logger.info("tenant_pool: pool dibuat untuk db_connection %s (total %d)",
                                cid, len(self._pools))
                    tutup.extend(self._ambil_lru())
                    tutup.extend(self._ambil_idle(kecuali=cid))
                return pool
        finally:
            if tutup:
                await self._tutup(tutup)

    def _ambil_cache(self, cid, fingerprint, tutup: list):
        """Cache hit -> pool (posisi LRU diperbarui). Wajib dipanggil di bawah lock global."""
        entri = self._pools.get(cid)
        if entri is not None and entri.get('fingerprint') != fingerprint:
            tutup.append((cid, self._pools.pop(cid)))
            entri = None
        tutup.extend(self._ambil_idle(kecuali=cid))
        if entri is None:
            return None
        entri["terakhir"] = time.monotonic()
        self._pools.move_to_end(cid)
        return entri["pool"]

    async def close_all(self) -> None:
        """Tutup SEMUA pool (dipanggil saat shutdown app / rotasi kredensial)."""
        async with self._lock:
            semua = list(self._pools.items())
            self._pools.clear()
        await asyncio.gather(*(self._tutup([item]) for item in semua))
        if self._penutupan_latar:
            # Shutdown/rotasi tidak boleh menggantung selamanya karena satu koneksi bocor.
            _, sisa = await asyncio.wait(set(self._penutupan_latar), timeout=self._batas_tunggu_tutup)
            if sisa:
                logger.warning("tenant_pool: %d pool masih menunggu koneksi dikembalikan saat close_all", len(sisa))
        logger.info("tenant_pool: semua pool ditutup")

    @property
    def jumlah_pool(self) -> int:
        """Jumlah pool ter-cache (untuk metrik/test)."""
        return len(self._pools)

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------
    async def _buat_pool(self, row: dict, cid) -> Any:
        password = self._dekripsi_password(row)
        try:
            if SourceConfig(**row).db_engine == 'clickhouse':
                from app.services.clickhouse_adapter import ClickHousePool
                return await ClickHousePool(row,password,self._pool_max_size).initialize()
            if SourceConfig(**row).db_engine != 'postgresql':
                from app.services.database_adapters import AdapterPool
                return await AdapterPool(row,password,self._pool_max_size).initialize()
            from app.services.database_adapters import quote_identifier
            source=SourceConfig(**row)
            schemas = source.db_schemas
            if schemas is None:
                raise TenantPoolError(f"db_connection {cid} tidak memiliki cakupan skema")
            options: dict[str, Any] = {'server_settings': {'search_path': ','.join(quote_identifier(name, 'postgresql') for name in schemas)}}
            options['ssl']=opsi_ssl_postgres(source)
            return await self._connector(
                host=row["db_host"], port=int(row["db_port"]),
                database=row["db_name"], user=row["db_username"],
                password=password, max_size=self._pool_max_size,**options)
        except KeyError as e:
            raise TenantPoolError(f"db_connection {cid} tidak lengkap: kolom {e} hilang") from e
        except Exception as e:
            raise TenantPoolError(
                f"gagal membuat pool untuk db_connection {cid}: {type(e).__name__}") from e

    @staticmethod
    def _dekripsi_password(row: dict) -> str:
        """Kredensial db_connections tersimpan Fernet-encrypted (lihat
        encrypt_credential saat onboarding). Kegagalan dekripsi = error jelas,
        bukan fallback diam-diam (jangan pernah mencoba password mentah)."""
        tersimpan = row.get("db_password")
        if not tersimpan:
            raise TenantPoolError(
                f"db_connection {row.get('id')} tidak punya db_password")
        try:
            return decrypt_credential(tersimpan)
        except Exception as e:
            raise TenantPoolError(
                "kredensial tidak dapat didekripsi (periksa FERNET_KEY)") from e

    def _ambil_lru(self) -> list:
        """Keluarkan pool paling lama tak dipakai sampai jumlah <= max_pools (di bawah lock)."""
        keluar = []
        while len(self._pools) > self._max_pools:
            cid_lama, entri = self._pools.popitem(last=False)
            logger.info("tenant_pool: LRU evict db_connection %s", cid_lama)
            keluar.append((cid_lama, entri))
        return keluar

    def _ambil_idle(self, kecuali=None) -> list:
        """Keluarkan pool yang melebihi idle timeout (lazy sweep, di bawah lock)."""
        now = time.monotonic()
        keluar = []
        for cid in [cid for cid, e in self._pools.items()
                    if cid != kecuali and now - e["terakhir"] > self._idle_timeout]:
            logger.info("tenant_pool: idle timeout, tutup db_connection %s", cid)
            keluar.append((cid, self._pools.pop(cid)))
        return keluar

    async def _tutup(self, daftar: list) -> None:
        """Tutup pool yang sudah dikeluarkan dari cache, di luar lock global.

        Penutupan normal selesai cepat dan ditunggu. Bila sebuah pool masih menunggu koneksi
        dikembalikan lebih lama dari batas, permintaan ini berhenti menunggu dan penutupan
        diteruskan di latar (tidak diputus paksa: query yang masih jalan tetap selesai).
        """
        for cid, entri in daftar:
            tugas = asyncio.ensure_future(self._tutup_satu(cid, entri["pool"]))
            self._penutupan_latar.add(tugas)
            tugas.add_done_callback(self._penutupan_latar.discard)
            try:
                await asyncio.wait_for(asyncio.shield(tugas), self._batas_tunggu_tutup)
            except asyncio.TimeoutError:
                logger.warning("tenant_pool: penutupan pool %s masih menunggu koneksi, diteruskan di latar", cid)

    @staticmethod
    async def _tutup_satu(cid, pool) -> None:
        try:
            await pool.close()
        except Exception as e:  # jangan gagalkan sisa penutupan
            logger.warning("tenant_pool: gagal menutup pool %s: %s", cid, type(e).__name__)


# ----------------------------------------------------------------------
# Singleton module-level (pola get_core_pool di app.core.database) —
# interface tunggal yang dipakai seluruh backend untuk koneksi tenant.
# ----------------------------------------------------------------------
_tenant_pool_manager: TenantPoolManager | None = None


def get_tenant_pool_manager() -> TenantPoolManager:
    global _tenant_pool_manager
    if _tenant_pool_manager is None:
        _tenant_pool_manager = TenantPoolManager()
    return _tenant_pool_manager
