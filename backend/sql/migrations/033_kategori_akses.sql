-- 033: Katalog kategori bertingkat, pemetaan objek, dan izin kategori per role.
--
-- Fondasi dua tingkat admin (admin sistem vs admin perusahaan) dan akses data
-- berbasis kategori sampai level kolom. Migrasi ini BELUM mengubah perilaku
-- runtime: jalur izin lama tetap berlaku sampai admin mengaktifkan mode
-- kategori per sumber lewat `sumber_kategori_aktif.mode = 'kategori'`.
--
-- Selaras dengan fondasi dua tingkat admin yang SUDAH ADA di sistem PKL:
-- tabel `platform_admins` dan `company_admin_assignments` (di sana migrasi
-- 031_platform_admins / 037_company_admin_assignments) dibuat ulang di sini
-- dengan bentuk yang sama persis (IF NOT EXISTS, aman untuk database yang
-- sudah berisi) supaya dump dan penggabungan repo tetap kompatibel.
-- Akun demo di DB asal: admin (id 1) dan adminOp (id 31) = platform admin,
-- adminOp = admin perusahaan LCL.
--
-- Keputusan pemilik (2026-11-12/13) yang mengikat migrasi ini:
-- - izin = pohon kategori sedalam apa pun, CUD kategori hanya admin sistem
-- - admin perusahaan hanya MEMILIH kategori untuk role (baca nama katalog)
-- - role milik perusahaan, hak kategori dalam role boleh berbeda per cabang
-- - objek boleh masuk beberapa kategori: hak gabungan = union (cukup salah
--   satu kategori yang diberikan ke role)
-- - objek belum dipetakan TERTUTUP (fail-closed) saat sumber aktif
-- - migrasi bertahap per sumber, deny kolom lama tetap menang di atas kategori

-- 0. Fondasi dua tingkat admin (bentuk identik dengan sistem PKL).
--    platform_admins: delegasi kasta tertinggi. users.role='admin' tetap
--    diperlakukan sebagai platform admin oleh guard tanpa baris di sini.
CREATE TABLE IF NOT EXISTS platform_admins (
    user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    granted_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- company_admin_assignments: admin perusahaan per perusahaan. Pencabutan
-- memakai is_active=FALSE (bukan hapus) supaya jejak audit tetap utuh.
CREATE TABLE IF NOT EXISTS company_admin_assignments (
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    company_code VARCHAR(50) NOT NULL REFERENCES companies(code) ON DELETE CASCADE,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    granted_by_user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (user_id, company_code)
);

CREATE INDEX IF NOT EXISTS idx_company_admin_assignments_company_active
    ON company_admin_assignments (company_code, is_active, user_id);

-- 1. Pohon kategori. `kode` = jalur stabil (mis. "unit/spk-unit", "kol/hpp")
--    supaya pemetaan tidak bergantung pada nama tampilan yang bisa berubah.
CREATE TABLE IF NOT EXISTS kategori (
    id SERIAL PRIMARY KEY,
    kode VARCHAR(120) UNIQUE NOT NULL,
    nama VARCHAR(160) NOT NULL,
    deskripsi TEXT NOT NULL DEFAULT '',
    parent_id INTEGER REFERENCES kategori(id) ON DELETE RESTRICT,
    urutan INTEGER NOT NULL DEFAULT 0,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    CONSTRAINT kategori_kode_terisi CHECK (length(btrim(kode)) > 0),
    CONSTRAINT kategori_nama_terisi CHECK (length(btrim(nama)) > 0),
    CONSTRAINT kategori_bukan_diri_sendiri CHECK (parent_id IS NULL OR parent_id <> id)
);

CREATE INDEX IF NOT EXISTS idx_kategori_parent ON kategori (parent_id, urutan, nama);

-- 2. Pemetaan objek per sumber database (tabel/view/kolom -> kategori).
--    Identitas objek per sumber: nama tabel/view apa adanya dari katalog
--    (pencocokan case-insensitive, sumber berbeda tidak dianggap sama).
CREATE TABLE IF NOT EXISTS kategori_objek (
    id SERIAL PRIMARY KEY,
    kategori_id INTEGER NOT NULL REFERENCES kategori(id) ON DELETE CASCADE,
    db_connection_id INTEGER NOT NULL REFERENCES db_connections(id) ON DELETE CASCADE,
    objek_tipe VARCHAR(10) NOT NULL,
    objek_tabel VARCHAR(160) NOT NULL,
    objek_kolom VARCHAR(160),
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    created_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    CONSTRAINT kategori_objek_tipe CHECK (objek_tipe IN ('tabel', 'view', 'kolom')),
    CONSTRAINT kategori_objek_tabel_terisi CHECK (length(btrim(objek_tabel)) > 0),
    CONSTRAINT kategori_objek_kolom_konsisten
        CHECK ((objek_tipe = 'kolom') = (objek_kolom IS NOT NULL))
);

-- Satu pasangan objek-kategori hanya boleh tercatat sekali (idempotent import
-- dan update massal). Objek yang sama boleh ada di beberapa kategori — hak
-- efektifnya union saat evaluasi role.
CREATE UNIQUE INDEX IF NOT EXISTS uq_kategori_objek
    ON kategori_objek (kategori_id, db_connection_id, objek_tipe,
                       lower(objek_tabel), lower(coalesce(objek_kolom, '')));
CREATE INDEX IF NOT EXISTS idx_kategori_objek_sumber
    ON kategori_objek (db_connection_id, objek_tipe, lower(objek_tabel));
CREATE INDEX IF NOT EXISTS idx_kategori_objek_kategori ON kategori_objek (kategori_id);

-- 3. Pemberian kategori ke role: per perusahaan, branch_code NULL berarti
--    berlaku untuk SEMUA cabang perusahaan. Role yang sama bisa punya hak
--    berbeda di perusahaan/cabang lain (keputusan pemilik: "yang b").
CREATE TABLE IF NOT EXISTS role_kategori (
    id SERIAL PRIMARY KEY,
    role VARCHAR(30) NOT NULL REFERENCES role_registry(role) ON DELETE CASCADE,
    company_code VARCHAR(50) NOT NULL REFERENCES companies(code) ON DELETE CASCADE,
    branch_code VARCHAR(50) REFERENCES branches(code) ON DELETE CASCADE,
    kategori_id INTEGER NOT NULL REFERENCES kategori(id) ON DELETE CASCADE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    created_by INTEGER REFERENCES users(id) ON DELETE SET NULL
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_role_kategori
    ON role_kategori (role, company_code, coalesce(branch_code, '*'), kategori_id);
CREATE INDEX IF NOT EXISTS idx_role_kategori_role
    ON role_kategori (role, company_code, branch_code);

-- 4. Status aktivasi kategori per sumber (migrasi bertahap per sumber).
--    Baris tidak ada / mode 'lama' -> jalur izin lama. Mode 'kategori' ->
--    enforcement kategori penuh (objek tanpa kategori otomatis tertutup).
CREATE TABLE IF NOT EXISTS sumber_kategori_aktif (
    db_connection_id INTEGER PRIMARY KEY REFERENCES db_connections(id) ON DELETE CASCADE,
    mode VARCHAR(10) NOT NULL DEFAULT 'lama',
    activated_at TIMESTAMPTZ,
    activated_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT sumber_kategori_mode CHECK (mode IN ('lama', 'kategori'))
);

-- 5. Kepemilikan role: NULL = role platform/bawaan (dibuat admin sistem).
--    Admin perusahaan hanya boleh mengelola role milik perusahaannya sendiri.
ALTER TABLE role_registry
    ADD COLUMN IF NOT EXISTS company_code VARCHAR(50)
        REFERENCES companies(code) ON DELETE CASCADE;

CREATE INDEX IF NOT EXISTS idx_role_registry_company ON role_registry (company_code);
