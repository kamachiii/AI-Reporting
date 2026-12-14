"""Bagian-bagian pertanyaan dinyatakan model, kelengkapannya dijaga aplikasi (rancangan bagian 29).

Pertanyaan seperti "stok parts dan jumlah unit terjual tahun 2023" butuh lebih dari satu query. Model menyatakannya
di argumen tool data (`run_sql`, `tanya_katalog`): `rencana_bagian` berisi judul semua bagian, `bagian` nomor bagian
yang dijawab panggilan itu. Aplikasi tidak menafsirkan kalimat pengguna untuk ini. Dari pernyataan itu aplikasi:

- tidak menutup giliran sebelum setiap bagian punya hasil (atau model berhenti sendiri);
- menampilkan hasil tiap bagian berurutan sebagai blok, tanpa panggilan model untuk memilih hasil;
- menandai bagian yang tidak terjawab, sehingga jawaban sebagian tidak tampil seolah-olah lengkap.

Tanpa rencana (satu bagian), tidak ada yang berubah.
"""
from __future__ import annotations

from pydantic import Field

MAKS_BAGIAN = 6
_MAKS_JUDUL = 80

# Dipakai kedua skema argumen (`TanyaKatalogArgs`, `ContextualRunSqlArgs`) supaya pernyataannya sama di kedua alat.
def bidang_bagian():
    return Field(default=None, ge=1, le=MAKS_BAGIAN,
                 description="Hanya bila rencana_bagian diisi: nomor bagian (mulai 1) yang dijawab panggilan ini.")


def bidang_rencana():
    return Field(
        default_factory=list, max_length=MAKS_BAGIAN,
        description="Hanya bila pertanyaan meminta beberapa hal yang butuh lebih dari satu query (mis. penjualan dan "
                    "pembelian; stok dan unit terjual): judul pendek SEMUA bagian, berurutan, sama di tiap "
                    "panggilan. Kosong bila satu query menjawab seluruh pertanyaan.")


def _judul(daftar) -> list[str]:
    bersih = [" ".join(str(j or "").split())[:_MAKS_JUDUL] for j in list(daftar or [])[:MAKS_BAGIAN]]
    return [j for j in bersih if j]


def dari_args(args) -> dict:
    """Pernyataan bagian dari argumen tool, untuk direkam pada percobaan. Hasil pendukung bukan bagian jawaban."""
    judul = _judul(getattr(args, "rencana_bagian", None))
    nomor = getattr(args, "bagian", None)
    if getattr(args, "result_role", None) == "supporting" or (not judul and nomor is None):
        return {}
    return {**({"bagian": nomor} if isinstance(nomor, int) else {}), **({"rencana_bagian": judul} if judul else {})}


def teruskan(argumen: dict) -> dict:
    """Bidang bagian dari argumen `tanya_katalog` yang ikut ke panggilan `run_sql` susunan aplikasi."""
    return {k: argumen[k] for k in ("bagian", "rencana_bagian") if argumen.get(k)}


def rencana(rekam: list) -> list[str]:
    """Judul bagian dari pernyataan pertama yang berisi minimal dua bagian; kosong bila tidak ada rencana."""
    for catatan in rekam:
        judul = _judul(catatan.get("rencana_bagian"))
        if len(judul) >= 2:
            return judul
    return []


def _terisi(rekam: list, eksekusi: list, jumlah: int) -> tuple[dict[int, dict], list[dict]]:
    """(hasil per nomor bagian, hasil jawaban tanpa nomor bagian yang sah)."""
    from app.services.agent_results import _eligible
    terisi, lepas = {}, []
    for hasil in eksekusi:
        if not _eligible(rekam, hasil):
            continue
        nomor = hasil.get("bagian")
        if isinstance(nomor, int) and not isinstance(nomor, bool) and 1 <= nomor <= jumlah:
            terisi[nomor] = hasil  # percobaan ulang bagian yang sama: hasil terakhir yang dipakai
        else:
            lepas.append(hasil)
    return terisi, lepas


def _pilihan_berlaku(rekam: list, eksekusi: list) -> dict | None:
    return next((e for e in eksekusi if e.get("selected_for_answer") is True
                 and e.get("selection_attempt_count") == len(rekam)
                 and e.get("selection_execution_count") == len(eksekusi)), None)


def _dari_rencana(hasil: dict | None) -> bool:
    return bool(hasil) and hasil.get("blok_rencana") == hasil.get("block_ids")


def pilih(rekam: list, eksekusi: list, akhir: bool = False) -> list[str]:
    """Pilih hasil tiap bagian sebagai jawaban berblok; mengembalikan judul bagian yang belum terjawab.

    Selama giliran berjalan (`akhir=False`) pilihan hanya dibuat bila rencana lengkap, sehingga giliran tidak
    ditutup di hasil pertama. Di akhir giliran (`akhir=True`) bagian yang sudah terjawab tetap dipilih dan yang
    belum ditandai lewat `catatan`.

    Rencana tidak menimpa keputusan model yang lebih baru atau menebak: bila model sudah memilih hasilnya sendiri
    (respond_to_conversation), pilihan itu berlaku; bila rencana belum lengkap dan ada hasil jawaban tanpa nomor
    bagian (rencana dinyatakan terlambat), hasil itu tidak dicocokkan ke bagian mana pun dan model yang memilih.
    """
    judul = rencana(rekam)
    berlaku = _pilihan_berlaku(rekam, eksekusi)
    if not judul or (berlaku and not _dari_rencana(berlaku)):
        return []
    terisi, lepas = _terisi(rekam, eksekusi, len(judul))
    belum = [j for nomor, j in enumerate(judul, 1) if nomor not in terisi]
    if belum and lepas:
        return [] if akhir else belum
    if terisi and (akhir or not belum):
        from app.services.agent_results import choose_results
        urut = sorted(terisi)
        utama = choose_results(rekam, eksekusi, terisi[urut[0]]["result_id"],
                               [terisi[n]["result_id"] for n in urut[1:]], [judul[n - 1] for n in urut])
        utama["blok_rencana"] = list(utama["block_ids"])
    return belum


def catatan(rekam: list, eksekusi: list) -> str:
    """Kalimat penanda untuk ringkasan bila jawaban dipilih dari rencana dan ada bagian yang tidak terjawab."""
    judul = rencana(rekam)
    if not judul or not _dari_rencana(_pilihan_berlaku(rekam, eksekusi)):
        return ""
    terisi, _ = _terisi(rekam, eksekusi, len(judul))
    belum = [j for nomor, j in enumerate(judul, 1) if nomor not in terisi]
    return f" Belum terjawab: {'; '.join(belum)}." if belum else ""
