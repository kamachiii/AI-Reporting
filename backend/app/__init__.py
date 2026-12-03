"""Paket aplikasi DMS AI Platform.

Normalisasi parser sqlglot dipasang saat paket dimuat supaya setiap parse (gerbang SQL, bukti ringkasan, katalog)
memakai bentuk AST yang sama. Lihat `app/services/sqlglot_kompat.py`.
"""
from app.services import sqlglot_kompat as _sqlglot_kompat  # noqa: F401
