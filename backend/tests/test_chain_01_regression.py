"""Regression test for CHAIN-01: JWT Secret Leak x Trusted allowed_branches.

Memastikan dependensi keamanan require_user_role selalu me-re-query dan me-override
klaim allowed_branches dari database core (tabel user_branches), sehingga
pemalsuan token JWT dengan cabang tambahan tidak dapat membobol isolasi tenant.
"""
import asyncio
from jose import jwt
from app.core.config import settings
from app.core.security import require_user_role
from fastapi.security import HTTPAuthorizationCredentials


class _FakePool:
    """Mock core pool yang memverifikasi user_id=4 hanya punya cabang TST_01."""
    def __init__(self, role="user", is_active=True, branches=None):
        self._role = role
        self._is_active = is_active
        self._branches = branches or ["TST_01"]

    async def fetchrow(self, query, *args):
        if "FROM users" in query:
            return {"role": self._role, "is_active": self._is_active}
        if "FROM role_permissions" in query:
            return {"allowed_branches_mode": "assigned"}
        return None

    async def fetchval(self, query, *args):
        if "user_company_role_settings" in query:
            return None
        return None

    async def fetch(self, query, *args):
        if "FROM user_branches" in query:
            return [{"code": b} for b in self._branches]
        return []


def test_chain_01_forged_allowed_branches_overridden_from_db(monkeypatch):
    """Test bahwa klaim allowed_branches yang di-forge di JWT di-override oleh database."""
    # 1. Buat token dengan klaim palsu TST_02 (padahal di DB hanya punya TST_01)
    forged_claims = {
        "sub": "4",
        "user_id": 4,
        "username": "tester01",
        "role": "user",
        "allowed_branches": ["TST_01", "TST_02", "JKT_01"],  # FORGED!
    }
    token = jwt.encode(forged_claims, settings.secret_key, algorithm=settings.algorithm)
    credentials = HTTPAuthorizationCredentials(scheme="Bearer", credentials=token)

    # 2. Mock core pool database: user 4 HANYA memiliki penugasan TST_01
    fake_pool = _FakePool(role="user", is_active=True, branches=["TST_01"])
    async def _async_get_pool():
        return fake_pool

    import app.core.database as db_module
    monkeypatch.setattr(db_module, "get_core_pool", _async_get_pool)

    # 3. Eksekusi guard require_user_role
    user_context = asyncio.run(require_user_role(credentials))

    # 4. KONSISTENSI KEAMANAN:
    # user_context["allowed_branches"] WAJIB diambil dari DB (["TST_01"]),
    # BUKAN mempercayai klaim token JWT palsu (["TST_01", "TST_02", "JKT_01"]).
    assert "TST_02" not in user_context["allowed_branches"], (
        "VULNERABILITY DETECTED (CHAIN-01): allowed_branches dipercayai langsung dari JWT! "
        f"Ditemukan TST_02 dalam context: {user_context['allowed_branches']}"
    )
    assert user_context["allowed_branches"] == ["TST_01"]
