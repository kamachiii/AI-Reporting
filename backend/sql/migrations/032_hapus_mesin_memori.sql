-- 032: hapus mesin memori lama (SQL memory + antrean promosi KB).
--
-- Konteks: `sql_memory` adalah mesin jalur lama ("tier1") yang mencocokkan
-- pertanyaan ternormalisasi lalu me-replay SQL tersimpan, dan `promosi_kb`
-- adalah antrean naiknya entri approved ke KB. Keduanya hanya hidup di jalur
-- yang tidak lagi dipakai (tenant memakai `chat_mode = 'vanna'`), selalu kosong,
-- dan tidak pernah diisi oleh jalur Vanna SDK — sehingga tidak berpengaruh pada
-- jawaban. Menyimpannya berisiko dinyalakan kembali tanpa sengaja.
--
-- Migrasi ini hanya menghapus tabel (data kosong, tanpa migrasi data).

DROP TABLE IF EXISTS promosi_kb;
DROP TABLE IF EXISTS sql_memory;
