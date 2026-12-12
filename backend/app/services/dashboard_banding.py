"""Pembanding periode lalu dan rincian per cabang untuk dashboard admin.

Hanya membaca core DB (audit_logs, ai_usage_calls, branches, companies). Klausa WHERE datang dari
admin_dashboard (cakupan cabang yang sudah dipotong ke wilayah admin), jadi rincian tidak pernah memuat
cabang di luar wewenang pembacanya.
"""
from datetime import timedelta, timezone

from app.services.ai_usage import LOCAL_ZONE
from app.services.audit_reporting import RESULT_STATE_SQL

# Batas baris rincian: tabel dibaca manusia; cakupan sebesar itu disaring lewat filter perusahaan/cabang.
BATAS_RINCIAN = 200


def periode_pembanding(period, start, end, now):
    """Jendela pembanding sepanjang bagian periode yang sudah berjalan.

    Bulan ini (1-12 Des, s.d. jam sekarang) dibanding 1-12 Nov s.d. jam yang sama, bukan seluruh November;
    tanpa itu bulan berjalan selalu tampak turun. 'Semua' tidak punya pembanding.
    """
    if start is None:
        return None
    batas = min(end, now)
    if batas <= start:
        return None
    berjalan = batas - start
    lokal = start.astimezone(LOCAL_ZONE)
    if period == 'today':
        awal = lokal - timedelta(days=1)
    elif period == '7_days':
        awal = lokal - timedelta(days=7)
    elif period == 'month':
        awal = lokal.replace(year=lokal.year - (lokal.month == 1), month=lokal.month - 1 or 12, day=1)
    elif period == 'year':
        awal = lokal.replace(year=lokal.year - 1, month=1, day=1)
    else:
        awal = lokal - (end - start)
    awal = awal.astimezone(timezone.utc)
    return awal, min(awal + berjalan, start)


async def ringkasan_pembanding(connection, where, cabang, jendela):
    """Angka kartu dashboard untuk jendela pembanding; None bila tidak ada jendela."""
    if jendela is None:
        return None
    awal, akhir = jendela
    aktivitas = dict(await connection.fetchrow(f"""WITH scoped AS MATERIALIZED (
            SELECT execution_time_ms, COALESCE(ai_json_filter->>'category','')='admin' AS is_admin,
                   {RESULT_STATE_SQL} AS result_state
            FROM audit_logs WHERE {where})
        SELECT COUNT(*) AS total, COUNT(*) FILTER(WHERE result_state='success') AS success,
        AVG(execution_time_ms) FILTER(WHERE NOT is_admin AND result_state='success' AND execution_time_ms>=0)
            AS chat_avg_latency_ms,
        PERCENTILE_CONT(0.95) WITHIN GROUP (ORDER BY execution_time_ms)
            FILTER(WHERE NOT is_admin AND result_state='success' AND execution_time_ms>=0) AS chat_p95_latency_ms
        FROM scoped""", cabang, awal, akhir))
    pakai = dict(await connection.fetchrow(f"""SELECT
        COALESCE(SUM(total_tokens),0)::bigint AS reported_tokens,
        COALESCE(SUM(estimated_cost) FILTER(WHERE currency='USD'),0)::text AS usd_cost,
        COUNT(*) AS calls
        FROM ai_usage_calls WHERE {where}""", cabang, awal, akhir))
    total = aktivitas['total']
    rata = aktivitas.get('chat_avg_latency_ms')
    p95 = aktivitas.get('chat_p95_latency_ms')
    return {
        'start': awal, 'end_exclusive': akhir,
        'activity': {
            'total': total,
            'success': aktivitas['success'],
            'success_rate': round(aktivitas['success'] / total * 100, 1) if total else None,
            'chat_avg_latency_ms': float(rata) if rata is not None else None,
            'chat_p95_latency_ms': float(p95) if p95 is not None else None,
        },
        'usage': {'reported_tokens': pakai['reported_tokens'], 'usd_cost': pakai['usd_cost'], 'calls': pakai['calls']},
    }


async def rincian_cabang(connection, where, cabang, start, end):
    """Aktivitas, kegagalan, token, dan biaya USD per cabang pada periode terpilih.

    Diurutkan dari kegagalan terbanyak supaya cabang penyumbang masalah tampil di atas.
    """
    baris = await connection.fetch(f"""WITH audit AS (
            SELECT COALESCE(branch_code,'') AS kunci, COUNT(*) AS total,
            COUNT(*) FILTER(WHERE result_state='success') AS success,
            COUNT(*) FILTER(WHERE result_state IN ('error','rejected')) AS failed,
            AVG(execution_time_ms) FILTER(WHERE NOT is_admin AND result_state='success' AND execution_time_ms>=0)
                AS chat_avg_latency_ms
            FROM (SELECT branch_code, execution_time_ms,
                         COALESCE(ai_json_filter->>'category','')='admin' AS is_admin,
                         {RESULT_STATE_SQL} AS result_state
                  FROM audit_logs WHERE {where}) scoped
            GROUP BY 1),
        pakai AS (
            SELECT COALESCE(branch_code,'') AS kunci, COALESCE(SUM(total_tokens),0)::bigint AS reported_tokens,
            COALESCE(SUM(estimated_cost) FILTER(WHERE currency='USD'),0)::text AS usd_cost,
            COUNT(*) FILTER(WHERE estimated_cost IS NULL OR currency IS DISTINCT FROM 'USD') AS usd_unknown_calls
            FROM ai_usage_calls WHERE {where} GROUP BY 1)
        SELECT NULLIF(COALESCE(a.kunci, p.kunci), '') AS branch_code, b.name AS branch_name,
               c.name AS company_name,
               COALESCE(a.total,0) AS total, COALESCE(a.success,0) AS success, COALESCE(a.failed,0) AS failed,
               a.chat_avg_latency_ms, COALESCE(p.reported_tokens,0) AS reported_tokens,
               COALESCE(p.usd_cost,'0') AS usd_cost, COALESCE(p.usd_unknown_calls,0) AS usd_unknown_calls
        -- Aktivitas tanpa cabang (aksi admin global) dikunci '' karena FULL JOIN butuh syarat kesamaan biasa.
        FROM audit a FULL JOIN pakai p ON p.kunci = a.kunci
        LEFT JOIN branches b ON b.code = COALESCE(a.kunci, p.kunci)
        LEFT JOIN companies c ON c.code = b.company_code
        ORDER BY COALESCE(a.failed,0) DESC, COALESCE(a.total,0) DESC, 1 NULLS LAST
        LIMIT {BATAS_RINCIAN}""", cabang, start, end)
    hasil = []
    for row in baris:
        nilai = dict(row)
        nilai['success_rate'] = round(nilai['success'] / nilai['total'] * 100, 1) if nilai['total'] else None
        rata = nilai['chat_avg_latency_ms']
        nilai['chat_avg_latency_ms'] = float(rata) if rata is not None else None
        hasil.append(nilai)
    return hasil
