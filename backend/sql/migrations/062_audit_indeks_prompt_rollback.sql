-- Rollback 062: buang indeks trigram prompt_text. Tidak ada data hilang; pencarian `q` tetap benar, hanya lebih lambat.
-- Ekstensi pg_trgm tidak dibuang (masih dipakai indeks tabel anak 059).
DROP INDEX IF EXISTS idx_audit_logs_prompt_trgm;
