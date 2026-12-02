"""Review 1.7: kueri kuota hanya memindai jendela siklus + bulan, bukan seluruh riwayat cabang.

Tanpa rentang di WHERE, setiap panggilan AI memindai semua baris ai_usage_calls milik cabang (FILTER
hanya membuang setelah dibaca), sehingga biaya pemeriksaan kuota tumbuh terus seiring umur cabang.
"""
from datetime import UTC, datetime, time

import pytest

from app.services.ai_entitlements import quota_usage


class PoolRekam:
    def __init__(self):
        self.panggilan = []

    async def fetchrow(self, sql, *args):
        self.panggilan.append((sql, args))
        return {}


@pytest.mark.anyio
async def test_kuota_membatasi_rentang_di_where():
    pool = PoolRekam()
    hasil = await quota_usage(pool, {'branch_code': 'TST_01', 'quota_period': 'daily',
                                     'quota_timezone': 'Asia/Jakarta', 'quota_reset_time': time(0),
                                     'daily_token_quota': 1000},
                              now=datetime(2026, 12, 2, 5, tzinfo=UTC))
    sql, args = pool.panggilan[0]
    where = sql.split('FROM ai_usage_calls', 1)[1]
    assert 'created_at >= LEAST($2::timestamptz,$4::timestamptz)' in where
    assert 'created_at < GREATEST($3::timestamptz,$5::timestamptz)' in where
    _, mulai_siklus, akhir_siklus, mulai_bulan, akhir_bulan = args
    assert mulai_bulan <= mulai_siklus < akhir_siklus <= akhir_bulan
    assert hasil['tokens_used'] == 0 and hasil['tokens_remaining'] == 1000
