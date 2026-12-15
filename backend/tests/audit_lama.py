"""Ekspresi SQL LAMA (sebelum Task 5) yang menurunkan kategori, kelas, dan hasil log dari JSON `ai_json_filter`.

Disalin apa adanya sebagai pembanding: tes integrasi membuktikan bahwa pembaca yang kini membaca kolom nyata
(`kategori`, `kelas`, `hasil`) menghasilkan jawaban yang sama dengan ekspresi lama pada data nyata. Jangan
diimpor oleh kode aplikasi dan jangan "diperbarui" mengikuti kode: nilainya adalah fotokopi perilaku lama.
"""
from app.services import audit_kelas as k

RESULT_STATE_SQL_LAMA = """CASE WHEN status='partial' OR ai_json_filter#>>'{failure,code}'='partial_result'
    OR ai_json_filter#>>'{trace,failure,code}'='partial_result' THEN 'partial'
    WHEN status='success' THEN 'success' WHEN status='rejected' THEN 'rejected'
    WHEN status IN ('error','failed') THEN 'error' ELSE 'other' END"""

ADMIN_LAMA = "COALESCE(ai_json_filter->>'category','')='admin'"


def result_state_sql_lama(alias=''):
    prefix = f'{alias}.' if alias else ''
    return (RESULT_STATE_SQL_LAMA.replace('ai_json_filter', prefix + 'ai_json_filter')
            .replace('status', prefix + 'status'))


def kategori_lama(alias='') -> str:
    p = f'{alias}.' if alias else ''
    return f"COALESCE({p}ai_json_filter->>'category', {p}ai_json_filter->>'mode', 'data_query')"


def _daftar_literal(kategori) -> str:
    return ", ".join(f"'{c}'" for c in kategori)


def kelas_lama(alias='') -> str:
    return kelas_dari_lama(kategori_lama(alias))


def kelas_dari_lama(kat: str) -> str:
    """CASE kelas lama atas ekspresi kategori `kat` (JSON lama atau kolom `kategori_log` migrasi 055)."""
    return (f"(CASE WHEN {kat} IN ({_daftar_literal(k.KATEGORI_ADMIN)}) THEN 'admin' "
            f"WHEN {kat} IN ({_daftar_literal(k.KATEGORI_UJI)}) THEN 'uji' ELSE 'pengguna' END)")
