"""Larangan lookup nama langsung ke peta tabel skema (Fase 1.2).

`schema['tables'].get('untt_penjualan')` diam-diam gagal di sumber berhuruf campuran (`UntT_Penjualan` di ClickHouse)
dan aturan yang bergantung padanya berhenti berlaku tanpa galat. Nama kanonik aplikasi dipetakan lewat
`app.services.kamus_nama`. Pengecualian harus didaftarkan di bawah beserta alasannya.
"""
import re
from pathlib import Path

import pytest

pytestmark = pytest.mark.contract

APP = Path(__file__).resolve().parent.parent / "app"

POLA = [
    re.compile(r"""\.get\(\s*['"]tables['"][^)]*\)(?:\s*or\s*\{\})?\s*\)?\s*\.get\("""),
    re.compile(r"""\[\s*['"]tables['"]\s*\]\s*(?:\[|\.get\()"""),
    re.compile(r"""\b(?:tables|columns|tabel_skema)\s*\.get\(\s*['"][A-Za-z_]\w*['"]"""),
]

# (berkas relatif terhadap app/, potongan baris) -> alasan
IZIN = {
    ("services/sql_guard.py", "source_info = (schema_config.get('tables') or {}).get(tb.name, {})"):
        "verifier keamanan: nama dari SQL tulisan model harus persis sesuai aturan huruf ClickHouse",
    ("services/vanna_context.py", "info=((full_schema or schema).get('tables') or {}).get(table) or {}"):
        "kunci berasal dari iterasi nama fisik skema itu sendiri, bukan nama kanonik",
    ("services/kamus_nama.py", ""): "modul kamus itu sendiri",
}


def _diizinkan(berkas: str, baris: str) -> bool:
    return any(berkas == f and potongan in baris for f, potongan in IZIN)


def test_tidak_ada_lookup_nama_langsung_ke_peta_tabel_skema():
    temuan = []
    for path in sorted(APP.rglob("*.py")):
        berkas = path.relative_to(APP).as_posix()
        for nomor, baris in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if any(p.search(baris) for p in POLA) and not _diizinkan(berkas, baris):
                temuan.append(f"{berkas}:{nomor}: {baris.strip()}")
    assert not temuan, ("Lookup nama langsung ke skema; pakai kamus_nama(skema).tabel/kolom/info:\n"
                        + "\n".join(temuan))


def test_izin_masih_dipakai():
    # Izin yang tidak lagi cocok dengan baris mana pun harus dihapus supaya daftar tidak membengkak diam-diam.
    for (berkas, potongan), _ in IZIN.items():
        if not potongan:
            continue
        teks = (APP / berkas).read_text(encoding="utf-8")
        assert potongan in teks, f"izin usang: {berkas}: {potongan}"


@pytest.mark.parametrize("baris", [
    "info = (schema.get('tables') or {}).get('untt_penjualan')",
    "info = schema['tables']['untt_penjualan']",
    "info = schema['tables'].get(nama)",
    "if {'a'} <= columns.get('srvt_faktur', set()):",
])
def test_pola_menangkap_bentuk_lookup_langsung(baris):
    assert any(p.search(baris) for p in POLA)
