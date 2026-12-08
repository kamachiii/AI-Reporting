"""Review 1.16: suntingan katalog bersamaan tidak saling menimpa, dan pengesahan mengunci definisi yang diperiksa."""
import inspect

import pytest

from app.services import katalog_data as svc


def test_update_nol_baris_jadi_bentrok():
    with pytest.raises(svc.KatalogBentrok):
        svc._pastikan_tidak_bentrok("UPDATE 0")
    svc._pastikan_tidak_bentrok("UPDATE 1")


@pytest.mark.parametrize("fungsi, ekor", [(svc.ubah_dataset, 'lama["versi"], domain)'),
                                         (svc.ubah_metrik, 'lama["versi"])')])
def test_suntingan_bersyarat_versi_lama(fungsi, ekor):
    src = inspect.getsource(fungsi)
    assert "AND versi = $12" in src and ekor in src
    assert "_pastikan_tidak_bentrok(hasil_update)" in src


def test_pengesahan_mengunci_metrik_dan_dataset_lalu_validasi_di_koneksi_yang_sama():
    src = inspect.getsource(svc.sahkan_metrik)
    assert "FOR UPDATE OF m FOR SHARE OF d" in src
    assert "detail_metrik(conn, metrik_id)" in src
    assert "WHERE id = $1 AND versi = $3" in src
    assert src.index("FOR UPDATE OF m") < src.index("detail_metrik(conn") < src.index("status = 'disahkan'")


class _Conn:
    """Koneksi palsu: metrik id 5 versi 2, dataset valid; mencatat SQL."""

    def __init__(self, galat=None):
        self.sql, self.galat = [], galat

    async def fetchrow(self, sql, *a):
        self.sql.append(sql)
        if "FOR UPDATE OF m" in sql:
            return {"versi": 2, "versi_dataset": 1}
        return None

    async def execute(self, sql, *a):
        self.sql.append((sql, a))
        return "UPDATE 1"

    def transaction(self):
        return self

    async def __aenter__(self):
        return self

    async def __aexit__(self, *e):
        return False


class _Pool:
    def __init__(self, conn):
        self.conn = conn

    def acquire(self):
        return self.conn


@pytest.mark.anyio
async def test_metrik_bergalat_tidak_disahkan(monkeypatch):
    conn = _Conn()

    async def _ambil(*a):
        return {"id": 5}

    async def _detail(c, mid):
        return {"galat": "kolom hilang", "aktif": True}
    monkeypatch.setattr(svc, "_ambil_metrik", _ambil)
    monkeypatch.setattr(svc, "detail_metrik", _detail)
    with pytest.raises(svc.kd.DefinisiTidakValid):
        await svc.sahkan_metrik(_Pool(conn), 5, 1)
    assert not any(isinstance(x, tuple) and "disahkan" in x[0] for x in conn.sql)


@pytest.mark.anyio
async def test_pengesahan_memakai_versi_yang_dikunci(monkeypatch):
    conn = _Conn()

    async def _ambil(*a):
        return {"id": 5}

    async def _detail(c, mid):
        return {"galat": None, "aktif": True}
    monkeypatch.setattr(svc, "_ambil_metrik", _ambil)
    monkeypatch.setattr(svc, "detail_metrik", _detail)
    await svc.sahkan_metrik(_Pool(conn), 5, 9)
    sql, args = [x for x in conn.sql if isinstance(x, tuple)][0]
    assert "status = 'disahkan'" in sql and args == (5, 9, 2)
