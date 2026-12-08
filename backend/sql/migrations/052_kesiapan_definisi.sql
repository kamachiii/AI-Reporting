-- Fase 2: kesiapan definisi per sumber data.
-- profil_data       : hasil profil baca-saja per tabel/kolom (2.1), dengan sidik kolom saat diprofil.
-- uji_silang_dataset: angka dataset per tahun dibandingkan angka laporan resmi dealer (2.3).
-- relasi_dataset    : relasi antar dataset yang diusulkan/disahkan admin (2.4).
-- kesiapan_domain   : status Siap/Sebagian/Belum per sumber dan domain (2.5).
-- tenants.kesiapan_wajib: tenant yang sudah ada FALSE (jawaban tidak berubah), tenant baru TRUE.

CREATE TABLE IF NOT EXISTS profil_data (
    id SERIAL PRIMARY KEY,
    db_connection_id INTEGER NOT NULL REFERENCES db_connections(id) ON DELETE CASCADE,
    tabel VARCHAR(255) NOT NULL,
    kolom VARCHAR(255),
    jenis VARCHAR(20) NOT NULL CHECK (jenis IN ('tabel', 'tanggal', 'nominal', 'per_tahun', 'flag')),
    statistik JSONB NOT NULL DEFAULT '{}'::jsonb,
    status VARCHAR(20) NOT NULL DEFAULT 'ok' CHECK (status IN ('ok', 'ditolak', 'galat')),
    alasan TEXT,
    revisi_skema VARCHAR(64) NOT NULL,
    diprofil_oleh INTEGER REFERENCES users(id) ON DELETE SET NULL,
    diprofil_pada TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_profil_data
    ON profil_data (db_connection_id, tabel, (coalesce(kolom, '')), jenis);

CREATE TABLE IF NOT EXISTS uji_silang_dataset (
    id SERIAL PRIMARY KEY,
    dataset_id INTEGER NOT NULL REFERENCES dataset(id) ON DELETE CASCADE,
    tahun SMALLINT NOT NULL CHECK (tahun BETWEEN 1900 AND 2200),
    jumlah_dataset BIGINT,
    nominal_dataset NUMERIC(24, 2),
    jumlah_pembanding BIGINT,
    nominal_pembanding NUMERIC(24, 2),
    sumber_pembanding VARCHAR(300) NOT NULL CHECK (char_length(sumber_pembanding) >= 1),
    penjelasan TEXT,
    diperiksa_oleh INTEGER REFERENCES users(id) ON DELETE SET NULL,
    diperiksa_pada TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (dataset_id, tahun)
);

CREATE TABLE IF NOT EXISTS relasi_dataset (
    id SERIAL PRIMARY KEY,
    dataset_asal_id INTEGER NOT NULL REFERENCES dataset(id) ON DELETE CASCADE,
    dataset_tujuan_id INTEGER NOT NULL REFERENCES dataset(id) ON DELETE CASCADE,
    pasangan_kolom JSONB NOT NULL CHECK (jsonb_typeof(pasangan_kolom) = 'array'),
    kardinalitas VARCHAR(10) NOT NULL CHECK (kardinalitas IN ('1:1', 'n:1', '1:n')),
    sumber_usulan VARCHAR(20) NOT NULL DEFAULT 'manual'
        CHECK (sumber_usulan IN ('foreign_key', 'profil', 'manual')),
    status VARCHAR(20) NOT NULL DEFAULT 'usulan' CHECK (status IN ('usulan', 'disahkan', 'ditolak')),
    disahkan_oleh INTEGER REFERENCES users(id) ON DELETE SET NULL,
    disahkan_pada TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CHECK (dataset_asal_id <> dataset_tujuan_id)
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_relasi_dataset
    ON relasi_dataset (dataset_asal_id, dataset_tujuan_id, pasangan_kolom);

CREATE TABLE IF NOT EXISTS kesiapan_domain (
    db_connection_id INTEGER NOT NULL REFERENCES db_connections(id) ON DELETE CASCADE,
    domain VARCHAR(40) NOT NULL CHECK (domain IN ('penjualan_unit', 'pembelian', 'servis', 'stok')),
    status VARCHAR(10) NOT NULL CHECK (status IN ('siap', 'sebagian', 'belum')),
    alasan JSONB NOT NULL DEFAULT '[]'::jsonb,
    dihitung_pada TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (db_connection_id, domain)
);

ALTER TABLE tenants ADD COLUMN IF NOT EXISTS kesiapan_wajib BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE tenants ALTER COLUMN kesiapan_wajib SET DEFAULT TRUE
