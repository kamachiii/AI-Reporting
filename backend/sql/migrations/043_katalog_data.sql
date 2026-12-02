-- 043: katalog data buatan admin sistem (fase 3 docs/RANCANGAN-DATASET-DAN-METRIK.md)
--
-- Tiga lapisan baru di atas kategori: deskripsi objek (arti tabel/kolom), dataset
-- (sumber data bersih: FROM/JOIN + filter wajib terstruktur + tanggal acuan + grain)
-- dan metrik (ekspresi agregat di atas dataset, dengan pengesahan eksplisit).
-- Dataset bersifat virtual: aplikasi menyusunnya sebagai subquery, tidak ada objek
-- yang dibuat di database tenant. Setiap perubahan definisi menaikkan versi dan
-- menyimpan salinan definisi di katalog_versi agar audit jawaban bisa merujuk id+versi.
-- Idempotent. Rollback: 043_katalog_data_rollback.sql

CREATE TABLE IF NOT EXISTS objek_deskripsi (
    id SERIAL PRIMARY KEY,
    db_connection_id INTEGER NOT NULL REFERENCES db_connections(id) ON DELETE CASCADE,
    objek_tabel VARCHAR(160) NOT NULL,
    objek_kolom VARCHAR(160),
    deskripsi TEXT NOT NULL,
    updated_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT objek_deskripsi_tabel_terisi CHECK (length(btrim(objek_tabel)) > 0),
    CONSTRAINT objek_deskripsi_kolom_terisi CHECK (objek_kolom IS NULL OR length(btrim(objek_kolom)) > 0),
    CONSTRAINT objek_deskripsi_isi CHECK (length(btrim(deskripsi)) > 0 AND length(deskripsi) <= 1000)
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_objek_deskripsi
    ON objek_deskripsi (db_connection_id, lower(objek_tabel), lower(coalesce(objek_kolom, '')));

CREATE TABLE IF NOT EXISTS dataset (
    id SERIAL PRIMARY KEY,
    db_connection_id INTEGER NOT NULL REFERENCES db_connections(id) ON DELETE CASCADE,
    kode VARCHAR(60) NOT NULL,
    nama VARCHAR(160) NOT NULL,
    deskripsi TEXT NOT NULL DEFAULT '',
    sumber_sql_from TEXT NOT NULL,
    filter_wajib JSONB NOT NULL DEFAULT '[]'::jsonb,
    kolom_tanggal VARCHAR(330),
    grain VARCHAR(300) NOT NULL,
    dimensi JSONB NOT NULL DEFAULT '[]'::jsonb,
    versi INTEGER NOT NULL DEFAULT 1,
    aktif BOOLEAN NOT NULL DEFAULT TRUE,
    created_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT dataset_kode_identifier CHECK (kode ~ '^[a-z][a-z0-9_]{1,59}$'),
    CONSTRAINT dataset_nama_terisi CHECK (length(btrim(nama)) > 0),
    CONSTRAINT dataset_grain_terisi CHECK (length(btrim(grain)) > 0),
    CONSTRAINT dataset_filter_array CHECK (jsonb_typeof(filter_wajib) = 'array'),
    CONSTRAINT dataset_dimensi_array CHECK (jsonb_typeof(dimensi) = 'array'),
    CONSTRAINT dataset_versi_positif CHECK (versi >= 1)
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_dataset_kode ON dataset (db_connection_id, kode);

CREATE TABLE IF NOT EXISTS metrik (
    id SERIAL PRIMARY KEY,
    dataset_id INTEGER NOT NULL REFERENCES dataset(id) ON DELETE CASCADE,
    kode VARCHAR(60) NOT NULL,
    nama VARCHAR(160) NOT NULL,
    sinonim JSONB NOT NULL DEFAULT '[]'::jsonb,
    deskripsi TEXT NOT NULL DEFAULT '',
    ekspresi TEXT NOT NULL,
    aditif BOOLEAN NOT NULL,
    satuan VARCHAR(20) NOT NULL,
    status VARCHAR(10) NOT NULL DEFAULT 'draf',
    disahkan_oleh INTEGER REFERENCES users(id) ON DELETE SET NULL,
    disahkan_pada TIMESTAMPTZ,
    versi INTEGER NOT NULL DEFAULT 1,
    aktif BOOLEAN NOT NULL DEFAULT TRUE,
    created_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT metrik_kode_identifier CHECK (kode ~ '^[a-z][a-z0-9_]{1,59}$'),
    CONSTRAINT metrik_nama_terisi CHECK (length(btrim(nama)) > 0),
    CONSTRAINT metrik_ekspresi_terisi CHECK (length(btrim(ekspresi)) > 0),
    CONSTRAINT metrik_sinonim_array CHECK (jsonb_typeof(sinonim) = 'array'),
    CONSTRAINT metrik_satuan CHECK (satuan IN ('rupiah', 'unit', 'dokumen', 'persen', 'hari', 'lainnya')),
    CONSTRAINT metrik_status CHECK (status IN ('draf', 'disahkan')),
    CONSTRAINT metrik_pengesahan_lengkap
        CHECK ((status = 'disahkan') = (disahkan_pada IS NOT NULL)),
    CONSTRAINT metrik_versi_positif CHECK (versi >= 1)
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_metrik_kode ON metrik (dataset_id, kode);

-- Salinan definisi per versi. Dataset/metrik yang dihapus tetap meninggalkan
-- riwayatnya (tanpa foreign key) karena audit jawaban lama merujuk ke sini.
CREATE TABLE IF NOT EXISTS katalog_versi (
    id SERIAL PRIMARY KEY,
    entitas VARCHAR(10) NOT NULL,
    entitas_id INTEGER NOT NULL,
    versi INTEGER NOT NULL,
    definisi JSONB NOT NULL,
    dibuat_oleh INTEGER REFERENCES users(id) ON DELETE SET NULL,
    dibuat_pada TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT katalog_versi_entitas CHECK (entitas IN ('dataset', 'metrik'))
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_katalog_versi ON katalog_versi (entitas, entitas_id, versi);
