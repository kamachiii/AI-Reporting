import pytest
from types import SimpleNamespace

import init_db
from init_db import (
    _allow_backup_rotation,
    _allow_migration_without_backup,
    _bootstrap_passwords,
    _enforce_backup_policy,
)


def test_backup_streams_to_disk_and_rejects_empty_dump(monkeypatch, tmp_path):
    dump_path = str(tmp_path / "database.sql")

    def successful_dump(command, **options):
        options["stdout"].write(b"CREATE TABLE safe_fixture;\n")
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(init_db.subprocess, "run", successful_dump)
    success, return_code, size = init_db._write_database_backup([], dump_path, {})

    assert (success, return_code, size) == (True, 0, len(b"CREATE TABLE safe_fixture;\n"))
    assert open(dump_path, "rb").read() == b"CREATE TABLE safe_fixture;\n"

    def empty_dump(command, **options):
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(init_db.subprocess, "run", empty_dump)
    success, return_code, size = init_db._write_database_backup([], dump_path, {})

    assert (success, return_code, size) == (False, 0, 0)
    assert not (tmp_path / "database.sql").exists()


def test_backup_bypass_is_disabled_by_default(monkeypatch):
    monkeypatch.delenv("ALLOW_DB_MIGRATION_WITHOUT_BACKUP", raising=False)

    assert _allow_migration_without_backup() is False


@pytest.mark.parametrize("value", ["1", "true", "yes", "on", "TRUE"])
def test_backup_bypass_requires_an_explicit_truthy_setting(monkeypatch, value):
    monkeypatch.setenv("ALLOW_DB_MIGRATION_WITHOUT_BACKUP", value)

    assert _allow_migration_without_backup() is True


def test_failed_backup_aborts_and_does_not_rotate_existing_backups(monkeypatch):
    monkeypatch.delenv("ALLOW_DB_MIGRATION_WITHOUT_BACKUP", raising=False)
    monkeypatch.delenv("ROTATE_DB_BACKUPS", raising=False)
    rotated = []
    monkeypatch.setattr(init_db, "_rotate_backups", lambda *args, **kwargs: rotated.append(args))

    with pytest.raises(RuntimeError, match="migrasi dibatalkan"):
        _enforce_backup_policy(False, "unused")

    assert rotated == []


def test_backup_rotation_menyala_bawaan_dan_bisa_dimatikan(monkeypatch):
    rotated = []
    monkeypatch.setattr(init_db, "_rotate_backups", lambda *args, **kwargs: rotated.append((args, kwargs)))
    monkeypatch.delenv("ROTATE_DB_BACKUPS", raising=False)
    monkeypatch.delenv("BACKUP_KEEP", raising=False)

    assert _allow_backup_rotation() is True
    _enforce_backup_policy(True, "backup-dir")
    assert rotated == [(("backup-dir",), {"max_keep": 3})]

    rotated.clear()
    for nilai in ("false", "0", "no", "OFF"):
        monkeypatch.setenv("ROTATE_DB_BACKUPS", nilai)
        assert _allow_backup_rotation() is False
        _enforce_backup_policy(True, "backup-dir")
    assert rotated == []


@pytest.mark.parametrize("nilai,harapan", [(None, 3), ("5", 5), ("1", 1), ("0", 1), ("-4", 1), ("abc", 3)])
def test_jumlah_backup_yang_disimpan(monkeypatch, nilai, harapan):
    if nilai is None:
        monkeypatch.delenv("BACKUP_KEEP", raising=False)
    else:
        monkeypatch.setenv("BACKUP_KEEP", nilai)
    assert init_db._backup_keep() == harapan


def test_rotasi_menghapus_dump_dan_sql_lama_tetapi_bukan_berkas_lain(tmp_path):
    import os
    for i, nama in enumerate(["a.sql", "b.dump", "c.dump", "d.dump", "catatan.txt"]):
        (tmp_path / nama).write_bytes(b"x")
        os.utime(tmp_path / nama, (1000 + i, 1000 + i))
    init_db._rotate_backups(str(tmp_path), max_keep=2)
    assert sorted(p.name for p in tmp_path.iterdir()) == ["c.dump", "catatan.txt", "d.dump"]


@pytest.mark.parametrize("mode", ["docker", "langsung"])
def test_dump_memakai_format_custom_terkompresi(monkeypatch, mode):
    monkeypatch.setenv("BACKUP_PG_DUMP", mode)
    perintah = init_db.perintah_dump("ai-dms")
    assert "-Fc" in perintah and "-d" in perintah and perintah[-1] == "ai-dms"


@pytest.mark.parametrize("mode,awal", [("docker", ["docker", "exec", "-i", "dms_pg", "pg_restore", "--list"]),
                                       ("langsung", ["pg_restore", "--list"])])
def test_verifikasi_backup_memakai_pg_restore_list(monkeypatch, tmp_path, mode, awal):
    monkeypatch.setenv("BACKUP_PG_DUMP", mode)
    dump = tmp_path / "x.dump"
    dump.write_bytes(b"PGDMP")
    dipanggil = []

    def palsu(perintah, **opsi):
        dipanggil.append(perintah)
        return SimpleNamespace(returncode=0, stdout=b"; 1; 1259 16 TABLE public users")

    monkeypatch.setattr(init_db.subprocess, "run", palsu)
    assert init_db.verifikasi_backup(str(dump), {}) is True
    assert dipanggil[0][:len(awal)] == awal
    if mode == "langsung":
        assert dipanggil[0][-1] == str(dump)


def test_verifikasi_backup_gagal_bila_pg_restore_gagal_atau_tak_ada_tabel(monkeypatch, tmp_path):
    monkeypatch.setenv("BACKUP_PG_DUMP", "langsung")
    dump = tmp_path / "x.dump"
    dump.write_bytes(b"PGDMP")
    for hasil in (SimpleNamespace(returncode=1, stdout=b"TABLE"), SimpleNamespace(returncode=0, stdout=b"; kosong")):
        monkeypatch.setattr(init_db.subprocess, "run", lambda *a, **k: hasil)
        assert init_db.verifikasi_backup(str(dump), {}) is False

    def tak_ada(*a, **k):
        raise FileNotFoundError("pg_restore")

    monkeypatch.setattr(init_db.subprocess, "run", tak_ada)
    assert init_db.verifikasi_backup(str(dump), {}) is False


class _KoneksiPalsu:
    def __init__(self, ada_tabel, tercatat):
        self.ada_tabel, self.tercatat = ada_tabel, tercatat

    async def fetchval(self, sql, *a):
        return self.ada_tabel

    async def fetch(self, sql, *a):
        return [{"filename": f} for f in self.tercatat]


def test_backup_hanya_bila_ada_migrasi_tertunda(monkeypatch):
    import asyncio
    monkeypatch.setattr(init_db, "_berkas_migrasi", lambda: ["001_a.sql", "002_b.sql"])
    tertunda = lambda ada, tercatat: asyncio.run(init_db.ada_migrasi_tertunda(_KoneksiPalsu(ada, tercatat)))
    assert tertunda(True, ["001_a.sql", "002_b.sql"]) is False      # semua tercatat: tak perlu backup
    assert tertunda(True, ["001_a.sql"]) is True                   # 002 belum diterapkan
    assert tertunda(False, []) is True                             # tabel _migrations belum ada: tak bisa dipastikan
    assert tertunda(True, ["001_a.sql", "002_b.sql", "000_hantu.sql"]) is False  # catatan tanpa berkas diabaikan


def test_backup_dilewati_tanpa_migrasi_tertunda_dan_dump_dibuat_bila_tertunda(monkeypatch, tmp_path):
    import asyncio
    dibuat = []
    monkeypatch.setattr(init_db, "_write_database_backup",
                        lambda cmd, path, env: (dibuat.append(path), (True, 0, 10))[1])
    monkeypatch.setattr(init_db, "verifikasi_backup", lambda path, env: True)
    monkeypatch.setattr(init_db, "_enforce_backup_policy", lambda *a, **k: None)
    monkeypatch.setattr(init_db, "_berkas_migrasi", lambda: ["001_a.sql"])

    asyncio.run(init_db._backup_sebelum_migrasi(_KoneksiPalsu(True, ["001_a.sql"]), "ai-dms"))
    assert dibuat == []
    asyncio.run(init_db._backup_sebelum_migrasi(_KoneksiPalsu(True, []), "ai-dms"))
    assert len(dibuat) == 1 and dibuat[0].endswith(".dump")


def test_backup_yang_gagal_verifikasi_dibuang_dan_dianggap_gagal(monkeypatch, tmp_path):
    import asyncio
    jalur = tmp_path / "rusak.dump"
    jalur.write_bytes(b"x")
    keputusan = []
    monkeypatch.setattr(init_db, "_write_database_backup", lambda cmd, path, env: (True, 0, 1))
    monkeypatch.setattr(init_db, "verifikasi_backup", lambda path, env: False)
    monkeypatch.setattr(init_db, "_enforce_backup_policy", lambda sukses, folder: keputusan.append(sukses))
    monkeypatch.setattr(init_db, "_berkas_migrasi", lambda: ["001_a.sql"])
    asyncio.run(init_db._backup_sebelum_migrasi(_KoneksiPalsu(False, []), "ai-dms"))
    assert keputusan == [False]


def test_bootstrap_passwords_are_required_and_error_does_not_echo_values(monkeypatch):
    secret = "local-only-bootstrap-password"
    monkeypatch.setenv("BOOTSTRAP_ADMIN_PASSWORD", secret)
    monkeypatch.delenv("BOOTSTRAP_USER_PASSWORD", raising=False)

    with pytest.raises(RuntimeError) as error:
        _bootstrap_passwords()

    assert "BOOTSTRAP_USER_PASSWORD" in str(error.value)
    assert secret not in str(error.value)


def test_bootstrap_passwords_must_be_long_enough_and_distinct(monkeypatch):
    monkeypatch.setenv("BOOTSTRAP_ADMIN_PASSWORD", "short")
    monkeypatch.setenv("BOOTSTRAP_USER_PASSWORD", "different-short")
    with pytest.raises(RuntimeError, match="at least 16 characters"):
        _bootstrap_passwords()

    shared = "a-long-bootstrap-password"
    monkeypatch.setenv("BOOTSTRAP_ADMIN_PASSWORD", shared)
    monkeypatch.setenv("BOOTSTRAP_USER_PASSWORD", shared)
    with pytest.raises(RuntimeError, match="must be different"):
        _bootstrap_passwords()


def test_bootstrap_passwords_respect_bcrypt_byte_limit(monkeypatch):
    monkeypatch.setenv("BOOTSTRAP_ADMIN_PASSWORD", "é" * 37)
    monkeypatch.setenv("BOOTSTRAP_USER_PASSWORD", "a-valid-distinct-password")

    with pytest.raises(RuntimeError, match="72 UTF-8 bytes"):
        _bootstrap_passwords()


def test_bootstrap_passwords_return_explicit_values(monkeypatch):
    admin = "admin-bootstrap-password-123"
    user = "user-bootstrap-password-456"
    monkeypatch.setenv("BOOTSTRAP_ADMIN_PASSWORD", admin)
    monkeypatch.setenv("BOOTSTRAP_USER_PASSWORD", user)

    assert _bootstrap_passwords() == (admin, user)
