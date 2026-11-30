"""Saring potongan SQL dari teks narasi untuk role yang tidak boleh melihat SQL.

Kebijakan: role di luar SQL_VISIBLE_ROLES tidak boleh melihat SQL (kolom `sql` diganti
penanda). Teks narasi dari AI (`ringkasan`) sebelumnya tidak ikut disaring, sehingga kalimat
seperti "dihitung dari SUM(untt_penjualan.hjakhir) dengan filter batal = false" membocorkan
nama tabel, kolom, dan rumus. Penyaring ini memotong klausa penjelas bermuatan kode, bukan
mengubah angka: bagian kalimat yang berisi hasil tetap dipertahankan.

Yang dianggap kode: pemanggilan fungsi agregat, pengenal berformat tabel.kolom atau
snake_case, perbandingan kolom (batal = false), dan kata kunci SQL huruf besar.
"""
import re

# snake_case dan tabel.kolom hanya untuk huruf kecil, supaya kata berhuruf besar awal
# (mis. akhir kalimat tanpa spasi) tidak terkena.
_POLA_KODE_KECIL = re.compile(
    r"\b[a-z][a-z0-9]*_[a-z0-9_]+(?:\.[a-z_][a-z0-9_]*)?\b"
    r"|\b[a-z][a-z0-9_]*\.[a-z_][a-z0-9_]{2,}\b")
_POLA_KODE_LAIN = re.compile(
    r"\b(?:SUM|COUNT|AVG|MIN|MAX|COALESCE|CAST|EXTRACT)\s*\("
    r"|\b[A-Za-z_][A-Za-z0-9_]*\s*(?:=|<>|!=|>=|<=)\s*(?:true|false|null|'[^']*'|\d)"
    r"|\b(?-i:SELECT|FROM|WHERE|GROUP BY|ORDER BY|JOIN|HAVING|LIMIT)\b",
    re.I)
_PENJELAS = re.compile(
    r"[,;]\s*(?:dihitung|diambil|dihasilkan|menggunakan|berdasarkan|dengan filter|menurut)\b", re.I)
# Tidak memisah kalimat setelah singkatan umum (s.d., dll., dsb., dst., yg.).
_PEMISAH_KALIMAT = re.compile(r"(?<!\bs\.d\.)(?<!\bdll\.)(?<!\bdsb\.)(?<!\bdst\.)(?<!\byg\.)(?<=[.!?])\s+")
_MINIMAL_SISA = 20
CADANGAN = "Hasil ditampilkan pada tabel di bawah."
# Respons tanpa tabel (klarifikasi, sapaan, penolakan): cadangan tidak boleh menyebut tabel.
CADANGAN_KLARIFIKASI = "Saya perlu klarifikasi sebelum menjawab. Bisa dijelaskan lebih spesifik maksud pertanyaannya?"
KUNCI_NARASI = ("ringkasan", "penjelasan", "narasi", "jawaban_teks")


def _posisi_kode(kalimat: str) -> int | None:
    posisi = [m.start() for m in (_POLA_KODE_KECIL.search(kalimat), _POLA_KODE_LAIN.search(kalimat)) if m]
    return min(posisi) if posisi else None


def _saring_kalimat(kalimat: str) -> str | None:
    awal = _posisi_kode(kalimat)
    if awal is None:
        return kalimat
    penjelas = [m for m in _PENJELAS.finditer(kalimat) if m.start() < awal]
    if penjelas:
        sisa = kalimat[:penjelas[-1].start()].rstrip(" ,;")
        if len(sisa) >= _MINIMAL_SISA and _posisi_kode(sisa) is None:
            return sisa + "."
    return None


def _saring_baris(baris: str) -> str:
    if _posisi_kode(baris) is None:
        return baris
    sisa = [x for x in (_saring_kalimat(k) for k in _PEMISAH_KALIMAT.split(baris.strip())) if x]
    return " ".join(sisa)


def saring_teks_sql(teks, cadangan=CADANGAN):
    """Teks tanpa potongan SQL, dengan susunan baris markdown dipertahankan.

    Baris biasa disaring per kalimat. Blok tabel markdown (baris berawalan `|`) yang memuat
    kode dibuang seluruhnya, karena tabel yang sama sudah tampil di antarmuka. Bila tidak ada
    isi tersisa, dipakai teks cadangan. Bukan string atau tanpa kode: apa adanya.
    """
    if not isinstance(teks, str) or not teks.strip():
        return teks
    if _posisi_kode(teks) is None:
        return teks
    keluar: list[str] = []
    blok: list[str] = []

    def tutup_blok():
        if blok and not any(_posisi_kode(b) is not None for b in blok):
            keluar.extend(blok)
        blok.clear()

    for baris in teks.split("\n"):
        if baris.lstrip().startswith("|"):
            blok.append(baris)
            continue
        tutup_blok()
        keluar.append(_saring_baris(baris) if baris.strip() else "")
    tutup_blok()
    hasil = re.sub(r"\n{3,}", "\n\n", "\n".join(keluar)).strip()
    return hasil or cadangan


def saring_narasi_respons(respons: dict) -> dict:
    """Salinan respons dengan kunci narasi (dan narasi di tabs) disaring."""
    if not isinstance(respons, dict):
        return respons
    salinan = dict(respons)
    ada_tabel = bool(salinan.get("rows") or salinan.get("tabs") or salinan.get("blocks"))
    cadangan = CADANGAN
    if not ada_tabel:
        cadangan = CADANGAN_KLARIFIKASI
        kurang = salinan.get("missing_information") or (salinan.get("pending_clarification") or {}).get("missing_information")
        if isinstance(kurang, str) and kurang.strip() and _posisi_kode(kurang) is None:
            cadangan = f"Saya perlu klarifikasi sebelum menjawab: {kurang.strip().rstrip('.')}."
    for kunci in KUNCI_NARASI:
        if isinstance(salinan.get(kunci), str):
            salinan[kunci] = saring_teks_sql(salinan[kunci], cadangan)
    if isinstance(salinan.get("tabs"), list):
        salinan["tabs"] = [saring_narasi_respons(t) if isinstance(t, dict) else t
                           for t in salinan["tabs"]]
    return salinan
