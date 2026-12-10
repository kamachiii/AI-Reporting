"""Penyusun teks KB untuk prompt agen: item KB runtime tenant -> blok teks system prompt / hasil tool KB.

Item berasal dari `vanna_context.runtime_kb_items` (KB tenant + global, dibatasi skema efektif role, disaring
katalog). Snapshot KB statis hasil POC M6 (`KB_SEMUA`, `ambil_kb_relevan`, generator `_gen_kb_context.py`)
dihapus 10 Des 2026: jalur produksi selalu memakai KB runtime, jadi snapshot itu tidak pernah dikirim ke model.
"""

from __future__ import annotations

from typing import Any, Iterable

MAKS_ITEM_DEFAULT = 40

# Jenis item yang merupakan few-shot (contoh SQL); dikecualikan bila POC_TANPA_FEWSHOT aktif.
JENIS_FEWSHOT = {"contoh_sql"}


JUDUL_JENIS = {
    "aturan_domain": "ATURAN DOMAIN (dari mesin custom)",
    "glosarium": "GLOSARIUM & DEFINISI METRIK",
    "relasi": "RELASI / JOIN ANTAR TABEL",
    "terlarang": "LARANGAN KERAS",
    "skema": "SKEMA TABEL KUNCI",
    "aturan_global": "ATURAN BISNIS KB GLOBAL",
    "contoh_sql": "CONTOH SQL TERVALIDASI (few-shot)",
    "fakta": "FAKTA TERVERIFIKASI DI DATABASE INI",
}

URUTAN_JENIS = list(JUDUL_JENIS.keys())


def susun_teks_kb(items: Iterable[dict[str, Any]], maks_char: int | None = None) -> str:
    """Susun item KB menjadi satu blok teks siap-inject ke system prompt."""
    items = list(items)
    per_jenis: dict[str, list[dict[str, Any]]] = {j: [] for j in URUTAN_JENIS}
    for it in items:
        per_jenis.setdefault(it["jenis"], []).append(it)

    baris: list[str] = [
        "=== KNOWLEDGE BASE DOMAIN (DMS OTOMOTIF - DATABASE OPERASIONAL) ===",
        "Konteks berisi skema, definisi dan kebijakan dengan sumber/status pembuktiannya.",
        "Gunakan skema efektif. Mapping/ukuran yang belum terverifikasi memerlukan bukti atau klarifikasi, bukan tebakan. Observasi historis bukan hasil query saat ini.",
    ]
    for jenis in URUTAN_JENIS:
        grup = per_jenis.get(jenis) or []
        if not grup:
            continue
        baris.append("")
        baris.append(f"## {JUDUL_JENIS[jenis]} ({len(grup)} item)")
        for it in grup:
            baris.extend(_baris_item(it))
    teks = "\n".join(baris)

    if maks_char and len(teks) > maks_char:
        teks = teks[:maks_char].rsplit("\n", 1)[0] + "\n    ... (KB dipotong karena batas panjang)"
    return teks


def _baris_item(it: dict[str, Any]) -> list[str]:
    """Baris teks satu item KB; dipakai bersama oleh kedua penyusun."""
    # Sumber dan status tinjauan (kb_review) adalah metadata audit, tidak dipakai model; tidak dikirim di prompt.
    baris = [f"- [{it['id']}] {it['judul']}"]
    if it.get('catatan_kardinalitas'):
        baris.append('    Kardinalitas: '+it['catatan_kardinalitas'])
    for ln in str(it["isi"]).splitlines():
        baris.append(f"    {ln}")
    return baris


def susun_teks_kb_stabil(items: Iterable[dict[str, Any]], khas_ids: Iterable[str],
                         indeks: dict[str, int], penanda: str,
                         dasar_ids: Iterable[str] | None = None,
                         penanda_domain: str = '') -> str:
    """Seperti susun_teks_kb, tetapi awal teksnya sama antar-pertanyaan.

    Provider men-cache awalan prompt yang identik. Susunan lama mengurutkan item
    menurut urutan pemilihan dan menulis jumlah item di header, sehingga satu
    item yang berbeda memutus awalan di dekat permulaan. Di sini:
      - item inti (bukan khas pertanyaan) lebih dulu, per jenis, diurutkan menurut
        posisinya di daftar sumber (`indeks`), bukan menurut urutan pemilihan;
      - header jenis tanpa hitungan item;
      - item khas pertanyaan menyusul setelah `penanda`, dengan aturan yang sama.
    Bila `dasar_ids` dan `penanda_domain` diberikan, item inti dibagi lagi: item
    dasar (himpunan yang sama untuk hampir semua pertanyaan, lihat
    vanna_context.item_dasar_ids) di depan, lalu item inti di luar dasar
    (tambahan domain) setelah `penanda_domain`, lalu item khas. Dengan begitu
    dasar dapat dibagi lintas domain, sedangkan tambahan domain tetap dibagi antar
    pertanyaan di domain yang sama.
    Isi setiap item dan item yang dikirim tidak berubah; hanya urutan dan hitungan.
    """
    khas = set(khas_ids or ())
    semua = list(items)
    akhir = len(indeks)

    def posisi(it: dict[str, Any]) -> tuple[int, str]:
        return (indeks.get(it["id"], akhir), str(it["id"]))

    def bagian(kelompok: list[dict[str, Any]]) -> list[str]:
        per_jenis: dict[str, list[dict[str, Any]]] = {}
        for it in sorted(kelompok, key=posisi):
            per_jenis.setdefault(it["jenis"], []).append(it)
        baris: list[str] = []
        for jenis in URUTAN_JENIS:
            grup = per_jenis.get(jenis) or []
            if not grup:
                continue
            baris.append("")
            baris.append(f"## {JUDUL_JENIS[jenis]}")
            for it in grup:
                baris.extend(_baris_item(it))
        return baris

    kepala = [
        "=== KNOWLEDGE BASE DOMAIN (DMS OTOMOTIF - DATABASE OPERASIONAL) ===",
        "Konteks berisi skema, definisi dan kebijakan dengan sumber/status pembuktiannya.",
        "Gunakan skema efektif. Mapping/ukuran yang belum terverifikasi memerlukan bukti atau klarifikasi, bukan tebakan. Observasi historis bukan hasil query saat ini.",
    ]
    inti = [it for it in semua if it["id"] not in khas]
    khusus = [it for it in semua if it["id"] in khas]
    if dasar_ids is not None and penanda_domain:
        dasar = set(dasar_ids)
        dasar_item = [it for it in inti if it["id"] in dasar]
        domain_item = [it for it in inti if it["id"] not in dasar]
    else:
        dasar_item, domain_item = inti, []
    teks = "\n".join(kepala + bagian(dasar_item))
    if domain_item:
        teks += penanda_domain + "\n".join(bagian(domain_item)).lstrip("\n")
    if khusus:
        teks += penanda + "\n".join(bagian(khusus)).lstrip("\n")
    return teks
