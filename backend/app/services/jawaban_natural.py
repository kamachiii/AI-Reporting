"""Kalimat jawaban deterministik yang terbaca wajar, hanya dari data terverifikasi.

Dipakai saat jawaban dibuat tanpa panggilan AI (skalar, satu baris, puncak bulanan). Kalimat
disusun dari nama kolom hasil, nilai pada baris SQL, dan periode yang diminta pengguna. Tidak
ada angka turunan (tanpa pembulatan, persentase, atau perbandingan baru) dan tidak ada klaim
yang tidak ada di baris hasil. Bila periode tidak dapat ditentukan dengan pasti, periodenya
dihilangkan, bukan ditebak.

PROGRES 3fe/3ff: kalimat lama "Hasil agregat: unit terjual = 350." terlalu kering untuk chat.
"""
import re
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

BULAN = ("Januari", "Februari", "Maret", "April", "Mei", "Juni",
         "Juli", "Agustus", "September", "Oktober", "November", "Desember")
_POLA_BULAN_TAHUN = re.compile(r"\b(" + "|".join(BULAN) + r")\s+(20\d{2})\b", re.I)
_POLA_TAHUN = re.compile(r"\b(20\d{2})\b")


def _kapital(teks: str) -> str:
    return teks[:1].upper() + teks[1:] if teks else teks


_SINGKATAN = {"wo", "spk", "ppn", "dpp", "hpp", "pkb"}


def label_kolom(nama: str) -> str:
    """Nama kolom hasil menjadi frasa: jumlah_unit -> 'jumlah unit'. Alias tak wajar -> 'hasil'.

    Singkatan umum ditulis kapital (WO, SPK, PPN) dan "rata rata" menjadi "rata-rata".
    """
    teks = str(nama or "").strip()
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,63}", teks):
        return "hasil"
    frasa = teks.replace("_", " ").lower()
    frasa = re.sub(r"\brata rata\b", "rata-rata", frasa)
    return " ".join(kata.upper() if kata in _SINGKATAN else kata for kata in frasa.split(" "))


def rapikan_angka(angka_terformat: str) -> tuple[str, bool]:
    """Angka format id-ID dengan lebih dari 2 digit pecahan dibulatkan ke 2 digit.

    Mengembalikan (teks, dibulatkan). Pembulatan ini hanya tampilan: rata-rata dari SQL
    bisa berpecahan belasan digit. Nilai persisnya tetap ada di tabel hasil, dan kalimat
    memberi tanda "sekitar" bila dibulatkan.
    """
    if "," not in angka_terformat:
        return angka_terformat, False
    bulat, pecahan = angka_terformat.rsplit(",", 1)
    if len(pecahan) <= 2:
        return angka_terformat, False
    try:
        nilai = Decimal(bulat.replace(".", "") + "." + pecahan)
    except InvalidOperation:
        return angka_terformat, False
    dibulatkan = nilai.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    teks = f"{dibulatkan:,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")
    return teks, True


def periode_kalimat(pertanyaan: str, spesifikasi: dict | None = None) -> str | None:
    """Periode untuk kalimat: 'bulan Juni 2025', 'tahun 2025', atau None bila tidak pasti.

    Utama dari teks pertanyaan (itu yang diminta dan ditegakkan verifier terhadap SQL). Bila
    pertanyaan lanjutan tidak menyebut periode, tahun tunggal dari spesifikasi permintaan yang
    diwarisi dipakai. Lebih dari satu periode berbeda berarti perbandingan atau rentang: None.
    """
    teks = str(pertanyaan or "")
    bulan_tahun = {(m.group(1).title(), m.group(2)) for m in _POLA_BULAN_TAHUN.finditer(teks)}
    tahun = set(_POLA_TAHUN.findall(teks))
    if bulan_tahun:
        if len(bulan_tahun) == 1 and tahun == {next(iter(bulan_tahun))[1]}:
            bulan, thn = next(iter(bulan_tahun))
            return f"bulan {bulan} {thn}"
        return None
    if len(tahun) == 1:
        return f"tahun {next(iter(tahun))}"
    if len(tahun) > 1:
        return None
    periods = [str(p) for p in ((spesifikasi or {}).get("periods") or [])]
    if len(periods) == 1 and re.fullmatch(r"20\d{2}", periods[0]):
        return f"tahun {periods[0]}"
    return None


def nilai_teks(angka_terformat: str, uang: bool) -> str:
    teks, dibulatkan = rapikan_angka(angka_terformat)
    teks = f"Rp {teks}" if uang else teks
    return f"sekitar {teks}" if dibulatkan else teks


def kalimat_skalar(label: str, angka_terformat: str, uang: bool, periode: str | None) -> str:
    """'Unit terjual tahun 2025: 350.' atau 'Total omzet bulan Desember 2024: Rp 31.920.000.000.'"""
    kepala = _kapital(label) + (f" {periode}" if periode else "")
    return f"{kepala}: {nilai_teks(angka_terformat, uang)}."


def kalimat_satu_baris(pasangan: list[tuple[str, str, bool]], periode: str | None) -> str:
    """'Tahun 2025: unit terjual 350; total omzet Rp 69.825.000.000.'"""
    bagian = [f"{label} {nilai_teks(angka, uang)}" for label, angka, uang in pasangan]
    isi = "; ".join(bagian)
    if periode:
        return f"{_kapital(periode)}: {isi}."
    return f"{_kapital(isi)}."


def kalimat_puncak(label: str, nilai: str, bulan: str) -> str:
    """'Unit terjual tertinggi pada Desember: 160.'"""
    return f"{_kapital(label)} tertinggi pada {bulan}: {nilai}."


def kalimat_rincian_bulanan(jumlah_bulan: int, periode: str | None, puncak: list[str]) -> str:
    kepala = "Rincian per bulan" + (f" {periode}" if periode else "") + f" ({jumlah_bulan} bulan)."
    return " ".join([kepala, *puncak])
