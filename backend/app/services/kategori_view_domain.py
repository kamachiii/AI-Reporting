"""Klasifikasi objek view/* ke domain, untuk pemecahan kategori.

Aturan berbasis awalan nama tabel (deterministik, bisa diaudit), lalu kata
kunci sebagai cadangan. Dipakai oleh dry-run dan penerapan.
"""
import re

# Awalan khas per modul ERP. Diperiksa berurutan; yang pertama cocok menang.
AWALAN = (
    ("service", ("srv", "service", "afterservice", "bengkel", "bodyrepair",
                 "foreman", "mechanic", "mekanik", "sparepart")),
    ("unit", ("untt", "untm", "unit", "spk", "sales", "prospek", "kredit",
              "leasing", "stnk", "bpkb", "testdrive", "insentif")),
    ("keuangan", ("acct", "accm", "acctm", "acctt", "gl", "fin", "tax", "pajak",
                  "jurnal", "journal", "invoice", "faktur", "voucher")),
    ("stok", ("stok", "stock", "inv", "gudang", "bahan", "pembelian", "barang")),
    ("sdm", ("hris", "payroll", "karyawan", "pegawai", "absen")),
    ("sistem", ("sys", "menu", "role", "user", "parameter", "audit", "log")),
)

# Kata kunci di tengah nama. Hanya dipakai bila awalan tidak menentukan.
KATA_KUNCI = (
    ("keuangan", ("piutang", "hutang", "tagihan", "kas", "bank", "pelunasan",
                  "pembayaran", "kwitansi", "giro", "budget", "hpp", "margin",
                  "komisi", "departemen", "account")),
    ("service", ("workorder", "service", "servis", "part", "klaim", "claim",
                 "asuransi", "survey", "teknisi")),
    ("unit", ("penjualan", "kendaraan", "pesanan", "aksesoris", "mobil", "motor",
              "_unit", "unit_")),
    ("stok", ("opname", "transfer", "penerimaan", "mutasi")),
    ("sdm", ("cuti", "departemen", "jabatan")),
    ("sistem", ("setting", "integrasi", "apibp", "errorlog")),
)

# Subjek lebih halus di dalam domain. Yang tidak cocok masuk "lain".
SUBJEK = {
    "keuangan": (
        ("interface", ("interface", "vwij")),
        ("piutang", ("piutang", "tagihan", "receivable")),
        ("hutang", ("hutang", "payable")),
        ("pajak", ("pajak", "fakturpajak", "ppn", "pph", "tax")),
        ("jurnal", ("jurnal", "journal", "gl_", "account")),
        ("pembayaran", ("pembayaran", "bayar", "pelunasan", "kwitans", "giro",
                        "uangmuka", "bon")),
        ("kas-bank", ("kas", "bank")),
    ),
    "service": (
        ("pencarian", ("cari", "find")),
        ("wo", ("wo", "workorder", "closewo")),
        ("part", ("part", "sparepart")),
        ("bahan", ("bahan", "stock")),
        ("pembayaran-faktur", ("pembayaran", "bayar", "faktur", "invoice", "kwitansi",
                               "pelunasan", "uangmuka")),
        ("asuransi-klaim", ("asuransi", "klaim", "claim", "survey", "surveyor")),
        ("booking", ("booking", "jadwal", "antrian", "reservasi")),
        ("master", ("master", "foreman", "mechanic", "mekanik", "teknisi")),
    ),
    "unit": (
        ("spk", ("spk", "registrasi")),
        ("kredit-leasing", ("kredit", "leasing", "akad", "angsuran")),
        ("penjualan", ("penjualan", "sales", "pesanan", "kendaraan", "norangka")),
        ("master-unit", ("model", "tipe", "merek", "warna", "master")),
    ),
    "stok": (
        ("penerimaan", ("penerimaan", "terima")),
        ("pembelian", ("pembelian", "supplier", "order")),
        ("transfer", ("transfer", "mutasi")),
        ("opname", ("opname", "stock", "stok")),
    ),
    "umum": (
        ("pencarian", ("cari", "find")),
        ("pemantauan", ("dashboard", "monitor", "status", "history", "log", "progress")),
        ("voucher", ("bon", "kwitans", "giro")),
    ),
    "sdm": (),
    "sistem": (),
}


def bersih(nama: str) -> str:
    return re.sub(r"[^a-z0-9]", "", nama.lower())


def domain(nama: str) -> str:
    n = bersih(nama)
    # View integrasi jurnal (`vw_ij_*`, `interfaceshowroom`) adalah keuangan,
    # bukan servis, meski namanya memuat "srvpart".
    if "interface" in n or n.startswith("vwij"):
        return "keuangan"
    for label, awalan in AWALAN:
        for a in awalan:
            if n.startswith(a):
                return label
    for label, kata in KATA_KUNCI:
        if any(k in n for k in kata):
            return label
    return "umum"


def subjek(nama: str, domain_objek: str) -> str | None:
    """Sub-domain bila aturannya ada; selain itu "lain" agar tidak melebar."""
    aturan = SUBJEK.get(domain_objek)
    if not aturan:
        return None
    n = bersih(nama)
    for label, kata in aturan:
        if any(k in n for k in kata):
            return label
    return "lain"


def bucket(kode: str) -> str:
    """Ambil dua segmen pertama (view/cari) agar pemecahan bisa diulang."""
    bagian = [b for b in kode.split("/") if b]
    return "/".join(bagian[:2])


def jalur_baru(kode_lama: str, nama_objek: str) -> str:
    """view/cari + cari_datapiutang -> view/cari/keuangan/piutang."""
    kode_lama = bucket(kode_lama)
    d = domain(nama_objek)
    s = subjek(nama_objek, d)
    return f"{kode_lama}/{d}/{s}" if s else f"{kode_lama}/{d}"