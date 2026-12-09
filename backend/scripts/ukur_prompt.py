"""Ukur isi prompt yang dikirim ke model untuk satu pertanyaan, tanpa memanggil provider.

Menjalankan jalur chat sungguhan (tenant, KB, skema, katalog, tool) lalu merekam payload panggilan model
pertama dan berhenti. Laporan: ukuran prompt sistem per bagian, definisi tool, dan pesan. Token ditaksir
dari jumlah karakter (/4); cukup untuk membandingkan sebelum/sesudah, bukan tagihan persis.

Semua tulisan ke core DB (audit, percakapan, pesan, insiden) terjadi dalam satu transaksi yang dibatalkan di
akhir, jadi pengukuran tidak muncul sebagai kegagalan di dashboard atau riwayat chat akun uji.

Contoh:
    .venv/Scripts/python.exe scripts/ukur_prompt.py --cabang TST_01 --akun tester01 \
        --tanya "Berapa total nilai faktur servis tahun 2025?" --simpan prompt.json
"""
from __future__ import annotations

import argparse
import asyncio
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


class _Terekam(Exception):
    """Menghentikan permintaan setelah payload pertama direkam."""


class _PoolTransaksi:
    """Core pool di atas satu koneksi bertransaksi; pemanggilan diurutkan karena satu koneksi tidak paralel."""

    def __init__(self, conn):
        self._conn, self._kunci = conn, asyncio.Lock()

    def __getattr__(self, nama):
        asli = getattr(self._conn, nama)
        if nama not in {"fetch", "fetchrow", "fetchval", "execute", "executemany"}:
            return asli

        async def berurut(*args, **kwargs):
            async with self._kunci:
                return await asli(*args, **kwargs)
        return berurut

    def acquire(self):
        pool = self

        class _Pinjam:
            async def __aenter__(self):
                return pool

            async def __aexit__(self, *_):
                return False
        return _Pinjam()

    async def release(self, _conn):
        return None


def _token(teks: str) -> int:
    return round(len(teks) / 4)


def bagian_prompt(teks: str) -> list[tuple[str, int]]:
    """Pecah prompt sistem per judul bagian (baris kapital diakhiri ':' atau '#'), urut ukuran terbesar."""
    potong = re.split(r"\n(?=(?:#+ |[A-Z][A-Z0-9 /&()_-]{3,}:))", teks)
    hasil = []
    for p in potong:
        judul = p.strip().splitlines()[0][:70] if p.strip() else "(kosong)"
        hasil.append((judul, len(p)))
    return sorted(hasil, key=lambda x: -x[1])


async def jalankan(cabang: str, akun: str, tanya: str, simpan: str | None, katalog: bool | None) -> int:
    import os
    if katalog is not None:
        os.environ["KATALOG_RUNTIME_ENABLED"] = "true" if katalog else "false"
    from app.core.database import get_core_pool
    from app.services.agen import vanna_agen
    from app.services.eval_runner import ambil_pengguna_eval
    from app.services.tenant_pool import get_tenant_pool_manager
    from app.services.vanna_engine import jalankan_mode_vanna

    rekaman: list[dict] = []

    async def transport_rekam(service, request):
        rekaman.append(service._build_payload(request))
        raise _Terekam()

    vanna_agen.panggil_llm_vanna_async_transport = transport_rekam
    inti = await get_core_pool()
    user_id = await inti.fetchval("SELECT id FROM users WHERE username = $1", akun)
    if user_id is None:
        print(f"akun '{akun}' tidak ditemukan")
        return 1
    async with inti.acquire() as conn:
        transaksi = conn.transaction()
        await transaksi.start()
        try:
            pool = _PoolTransaksi(conn)
            tester = await ambil_pengguna_eval(pool, user_id, cabang)
            await jalankan_mode_vanna(pool, get_tenant_pool_manager(), {**tester, "_use_vanna_sdk": True},
                                      tanya, cabang)
        except Exception:  # permintaan memang dihentikan setelah payload terekam
            pass
        finally:
            await transaksi.rollback()
    if not rekaman:
        print("payload tidak terekam (permintaan gagal sebelum memanggil model)")
        return 1
    payload = rekaman[0]
    pesan = payload.get("messages") or []
    sistem = "\n".join(str(m.get("content") or "") for m in pesan if m.get("role") == "system")
    lain = [m for m in pesan if m.get("role") != "system"]
    tools = json.dumps(payload.get("tools") or [], ensure_ascii=False)
    total = len(sistem) + len(tools) + len(json.dumps(lain, ensure_ascii=False))
    print(f"pertanyaan: {tanya}")
    print(f"TOTAL ~{_token(' ' * total):,} token ({total:,} karakter)")
    print(f"  prompt sistem ~{_token(sistem):,} token")
    print(f"  definisi tool ~{_token(tools):,} token ({len(payload.get('tools') or [])} tool)")
    print(f"  pesan lain    ~{_token(json.dumps(lain, ensure_ascii=False)):,} token ({len(lain)} pesan)")
    print("\nbagian prompt sistem terbesar:")
    for judul, n in bagian_prompt(sistem)[:20]:
        print(f"  ~{_token(' ' * n):>6,}  {judul}")
    for t in payload.get("tools") or []:
        f = t.get("function") or {}
        print(f"  tool {f.get('name')}: ~{_token(json.dumps(t, ensure_ascii=False)):,} token")
    if simpan:
        Path(simpan).write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"\npayload disimpan: {simpan}")
    return 0


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--cabang", default="TST_01")
    p.add_argument("--akun", default="tester01")
    p.add_argument("--tanya", default="Berapa total nilai faktur servis tahun 2025?")
    p.add_argument("--simpan")
    p.add_argument("--katalog", action="store_true", default=None, help="paksa katalog runtime nyala")
    p.add_argument("--tanpa-katalog", dest="katalog", action="store_false", help="paksa katalog runtime mati")
    a = p.parse_args()
    return asyncio.run(jalankan(a.cabang, a.akun, a.tanya, a.simpan, a.katalog))


if __name__ == "__main__":
    raise SystemExit(main())
