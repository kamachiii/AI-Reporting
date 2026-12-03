"""Satu sumber batas baris hasil chat (review 2.4).

Dulu sql_guard memakai MAX_LIMIT = 500 sendiri, terpisah dari QUERY_ROW_CAP, dan belasan penanda "terpotong"
memakai literal 500. Mengubah cap membuat penanda terpotong berbohong. Semua jalur hasil membaca nilai ini.
"""
from app.core.config import settings

MAX_LIMIT: int = settings.query_row_cap
