"""Status layanan AI per cabang untuk pengguna chat.

Pengguna tidak boleh membaca insiden admin, tetapi berhak tahu lebih awal bahwa jawaban kemungkinan
lambat atau gagal. Hanya dua fakta yang keluar: ada tidaknya masalah dan kapan terakhir terjadi.
"""
from __future__ import annotations

JENDELA_MENIT = 10


async def status_ai_cabang(pool, branch_code: str) -> dict:
    """Layanan AI dianggap bermasalah bila provider gagal dalam 10 menit terakhir dan belum ada
    panggilan AI yang berhasil sesudahnya di cabang yang sama."""
    terakhir = await pool.fetchval(
        """SELECT MAX(last_seen_at) FROM admin_error_incidents
           WHERE code = 'provider_failure' AND branch_code = $1
             AND last_seen_at > CURRENT_TIMESTAMP - make_interval(mins => $2)""",
        branch_code, JENDELA_MENIT)
    if terakhir is None:
        return {"bermasalah": False, "terakhir": None}
    pulih = await pool.fetchval(
        """SELECT EXISTS(SELECT 1 FROM ai_usage_calls
                         WHERE branch_code = $1 AND status = 'completed' AND created_at > $2)""",
        branch_code, terakhir)
    return {"bermasalah": not pulih, "terakhir": terakhir.isoformat()}
