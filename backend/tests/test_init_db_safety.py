import pytest

import init_db
from init_db import (
    _allow_backup_rotation,
    _allow_migration_without_backup,
    _bootstrap_passwords,
    _enforce_backup_policy,
)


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


def test_backup_rotation_is_opt_in(monkeypatch):
    rotated = []
    monkeypatch.setattr(init_db, "_rotate_backups", lambda *args, **kwargs: rotated.append((args, kwargs)))
    monkeypatch.delenv("ROTATE_DB_BACKUPS", raising=False)

    assert _allow_backup_rotation() is False
    _enforce_backup_policy(True, "backup-dir")
    assert rotated == []

    monkeypatch.setenv("ROTATE_DB_BACKUPS", "true")
    assert _allow_backup_rotation() is True
    _enforce_backup_policy(True, "backup-dir")
    assert rotated == [(("backup-dir",), {"max_keep": 3})]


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
