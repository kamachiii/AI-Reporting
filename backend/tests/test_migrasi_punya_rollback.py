"""Setiap migrasi wajib punya rollback terpisah (AGENTS.md §4), diuji naik-turun-naik di CI."""
import os

import init_db

MIGRASI = sorted(f for f in os.listdir(init_db.MIGRATIONS_DIR) if f.endswith(".sql"))


def test_setiap_migrasi_punya_rollback():
    naik = [f for f in MIGRASI if not f.endswith("_rollback.sql")]
    hilang = [f for f in naik if f.replace(".sql", "_rollback.sql") not in MIGRASI]
    assert not hilang, f"Migrasi tanpa rollback: {hilang}"


def test_tidak_ada_rollback_yatim():
    yatim = [f for f in MIGRASI if f.endswith("_rollback.sql") and f.replace("_rollback.sql", ".sql") not in MIGRASI]
    assert not yatim, f"Rollback tanpa migrasi: {yatim}"


def test_rollback_berisi_perintah_sql():
    for nama in MIGRASI:
        if nama.endswith("_rollback.sql"):
            with open(os.path.join(init_db.MIGRATIONS_DIR, nama), encoding="utf-8") as berkas:
                assert init_db.pecah_sql(berkas.read().replace("\r", "")), f"{nama} tidak berisi perintah"
