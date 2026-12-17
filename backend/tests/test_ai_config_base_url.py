"""Base URL provider AI hanya boleh http(s) dengan host; kosong berarti alamat bawaan provider."""
import pytest
from pydantic import ValidationError

from app.routers.admin.ai_configs import AIConfigCreate, AIConfigTestDraft, FetchModelsRequest

BASE = dict(scope="global", provider="openai", api_key="kunci-uji", model="gpt-uji")


@pytest.mark.parametrize("alamat", ["", "https://api.openai.com/v1", "http://localhost:11434/v1", "  https://x.id/v1  "])
def test_alamat_sah_diterima(alamat):
    assert AIConfigCreate(**BASE, base_url=alamat).base_url == alamat.strip()


@pytest.mark.parametrize("alamat", ["file:///etc/passwd", "ftp://host/x", "gopher://host", "api.openai.com/v1", "http://", "javascript:alert(1)"])
def test_alamat_tidak_sah_ditolak(alamat):
    with pytest.raises(ValidationError):
        AIConfigCreate(**BASE, base_url=alamat)
    with pytest.raises(ValidationError):
        AIConfigTestDraft(api_type="openai", base_url=alamat)
    with pytest.raises(ValidationError):
        FetchModelsRequest(provider="openai", base_url=alamat)


class _PoolPalsu:
    def __init__(self, hasil):
        self.hasil = hasil

    async def execute(self, *_args):
        return self.hasil


@pytest.mark.anyio
async def test_hapus_config_membedakan_baris_ada_dan_tidak_ada():
    from app.services import ai_config_data

    assert await ai_config_data.hapus_config(_PoolPalsu("DELETE 1"), 5) is True
    assert await ai_config_data.hapus_config(_PoolPalsu("DELETE 0"), 999) is False
