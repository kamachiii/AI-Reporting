// Pemformat tampilan kartu jawaban (dipindah apa adanya dari AssistantAnswerCard.jsx, review 4.4).
import { formatDurationMs } from '../../../utils/formatDuration';
import { formatPeriodLabel, periodHeader } from '../../../utils/periodLabels';
import { isKolomUang } from '../../../utils/smartInsights';
import { precisionSensitive, formatExactNumber, formatNumericCell } from '../../../utils/exactNumbers';
import { tampilSebagaiKode } from '../../../utils/kolomKode';
import { nominalRingkas } from '../../../utils/formatAngka';

export function formatDurasi(ms) {
  if (ms === null || ms === undefined) return null;
  return formatDurationMs(ms);
}

const COLUMN_LABEL_DICT = {
  tglinvoice: 'Tgl Invoice',
  tgl_invoice: 'Tgl Invoice',
  nomor: 'No. Transaksi',
  hpunit: 'Harga Pokok Unit',
  hpdpp: 'DPP Pembelian',
  hpppn: 'PPN Pembelian',
  hppbm: 'PPnBM Pembelian',
  hjunit: 'Harga Jual Unit',
  hargajual: 'Harga Jual',
  hargabeli: 'Harga Beli',
  cogs: 'COGS / HPP',
  hjakhir: 'Total Penjualan Akhir',
  totalestimasibiaya: 'Total Estimasi Biaya',
  nomor_customer: 'No. Customer',
  nopolisi: 'No. Polisi',
  penerima: 'Penerima / SA',
  nama_foreman: 'Nama Foreman',
  batal: 'Batal',
  retur: 'Retur',
  tahun: 'Tahun',
  bulan: 'Bulan',
  kategori: 'Kategori',
  divisi: 'Kategori',
  total_transaksi: 'Total Transaksi',
  total_omzet: 'Total Omzet',
  total_pembelian: 'Total Pembelian',
  total_penjualan: 'Total Penjualan',
  total_unit: 'Total Unit',
  total_unit_terjual: 'Unit Terjual',
  total_unit_dibeli: 'Unit Dibeli',
  kontribusi_omzet: 'Kontribusi Omzet',
  kode_parts: 'Kode Part',
  nama_parts: 'Nama Part',
  stockawal: 'Stok Awal',
  masuk: 'Stok Masuk',
  keluar: 'Stok Keluar',
  norangka: 'No. Rangka (VIN)',
  nochassis: 'No. Chassis',
  tipe: 'Tipe Kendaraan',
  warna: 'Warna',
};

export function formatHeaderKolom(colName) {
  if (!colName) return '';
  const clean = String(colName).trim().toLowerCase();
  const period = periodHeader(clean);
  if (period) return period;
  if (COLUMN_LABEL_DICT[clean]) return COLUMN_LABEL_DICT[clean];
  return clean
    .replace(/_/g, ' ')
    .replace(/\b\w/g, (c) => c.toUpperCase());
}

const KUANTITAS_KEYWORDS = [
  'jumlah', 'qty', 'count', 'cnt', 'banyak', 'total_unit', 'unit_terjual',
  'frekuensi', 'freq', 'banyaknya', 'nomor', 'kode',
  'kuantiti', 'kuantitas', 'quantity', 'transaksi', 'total_transaksi',
  'jumlah_transaksi', 'pkb', 'total_pkb', 'unit', 'total_item',
  'item_terjual', 'part_terjual', 'terjual_unit', 'pcs', 'lembar',
  'orang', 'pelanggan', 'customer', 'antrean',
];

export function bersihkanRingkasan(teks) {
  if (!teks) return '';
  return teks
    .replace(/Rp\s*([0-9]+(?:,[0-9]+)?)\s*M\b/g, 'Rp $1 Miliar')
    .replace(/Rp\s*([0-9]+(?:,[0-9]+)?)\s*Jt\b/g, 'Rp $1 Juta')
    .replace(/Rp\s*([0-9]+(?:,[0-9]+)?)\s*T\b/g, 'Rp $1 Triliun');
}

export function formatTanggalWaktu(nilai) {
  if (nilai === null || nilai === undefined) return null;
  if (typeof nilai !== 'string' && !(nilai instanceof Date)) return null;
  const str = typeof nilai === 'string' ? nilai.trim() : nilai.toISOString();
  if (!str) return null;

  // 1. Waktu saja: HH:mm:ss atau HH:mm
  const timeOnly = str.match(/^(\d{1,2}):(\d{2})(?::(\d{2}))?(?:\.\d+)?$/);
  if (timeOnly) {
    const hh = parseInt(timeOnly[1], 10);
    const mm = parseInt(timeOnly[2], 10);
    const ss = timeOnly[3] !== undefined ? parseInt(timeOnly[3], 10) : 0;
    if (hh >= 0 && hh <= 23 && mm >= 0 && mm <= 59 && ss >= 0 && ss <= 59) {
      const hhStr = String(hh).padStart(2, '0');
      const mmStr = String(mm).padStart(2, '0');
      return ss > 0 ? `${hhStr}:${mmStr}:${String(ss).padStart(2, '0')}` : `${hhStr}:${mmStr}`;
    }
  }

  // 2. Format ISO: YYYY-MM-DD atau YYYY/MM/DD
  const isoMatch = str.match(/^(\d{4})[-/](\d{1,2})[-/](\d{1,2})(?:[T\s](\d{1,2}):(\d{2})(?::(\d{2}))?(?:\.\d+)?(?:Z|[+-]\d{2}(?::?\d{2})?)?)?$/);
  if (isoMatch) {
    const year = parseInt(isoMatch[1], 10);
    const month = parseInt(isoMatch[2], 10);
    const day = parseInt(isoMatch[3], 10);
    if (year >= 1900 && year <= 2100 && month >= 1 && month <= 12 && day >= 1 && day <= 31) {
      // Gunakan local constructor (year, month - 1, day) untuk mencegah pergeseran zona waktu
      const d = new Date(year, month - 1, day);
      const dateFormatted = d.toLocaleDateString('id-ID', { day: '2-digit', month: 'short', year: 'numeric' });
      const hasTime = isoMatch[4] !== undefined && (
        parseInt(isoMatch[4], 10) !== 0
        || parseInt(isoMatch[5], 10) !== 0
        || (isoMatch[6] !== undefined && parseInt(isoMatch[6], 10) !== 0)
      );
      if (hasTime) {
        const hh = String(parseInt(isoMatch[4], 10)).padStart(2, '0');
        const mm = String(parseInt(isoMatch[5], 10)).padStart(2, '0');
        const ss = isoMatch[6] !== undefined ? parseInt(isoMatch[6], 10) : 0;
        const timeStr = ss > 0 ? `${hh}:${mm}:${String(ss).padStart(2, '0')}` : `${hh}:${mm}`;
        return `${dateFormatted}, ${timeStr}`;
      }
      return dateFormatted;
    }
  }

  // 3. Format DD/MM/YYYY atau DD-MM-YYYY
  const dmyMatch = str.match(/^(\d{1,2})[-/](\d{1,2})[-/](\d{4})(?:[T\s](\d{1,2}):(\d{2})(?::(\d{2}))?)?$/);
  if (dmyMatch) {
    const day = parseInt(dmyMatch[1], 10);
    const month = parseInt(dmyMatch[2], 10);
    const year = parseInt(dmyMatch[3], 10);
    if (year >= 1900 && year <= 2100 && month >= 1 && month <= 12 && day >= 1 && day <= 31) {
      const d = new Date(year, month - 1, day);
      const dateFormatted = d.toLocaleDateString('id-ID', { day: '2-digit', month: 'short', year: 'numeric' });
      const hasTime = dmyMatch[4] !== undefined && (
        parseInt(dmyMatch[4], 10) !== 0
        || parseInt(dmyMatch[5], 10) !== 0
        || (dmyMatch[6] !== undefined && parseInt(dmyMatch[6], 10) !== 0)
      );
      if (hasTime) {
        const hh = String(parseInt(dmyMatch[4], 10)).padStart(2, '0');
        const mm = String(parseInt(dmyMatch[5], 10)).padStart(2, '0');
        const ss = dmyMatch[6] !== undefined ? parseInt(dmyMatch[6], 10) : 0;
        const timeStr = ss > 0 ? `${hh}:${mm}:${String(ss).padStart(2, '0')}` : `${hh}:${mm}`;
        return `${dateFormatted}, ${timeStr}`;
      }
      return dateFormatted;
    }
  }

  return null;
}

/** Sel tabel: null/undefined tampil sebagai garis, tanggal/waktu, angka dan uang diformat id-ID rapi. */
export function formatSel(nilai, colName = '', kind = undefined) {
  if (nilai === null || nilai === undefined) return '—';
  if (tampilSebagaiKode(nilai, colName, kind)) return String(nilai).trim();
  if (precisionSensitive(nilai)) return formatExactNumber(nilai);
  const period = formatPeriodLabel(nilai, colName);
  if (period !== null) return period;

  // Format otomatis tanggal dan waktu (cerdas: tanggal saja, waktu saja, atau keduanya)
  const tglWaktu = formatTanggalWaktu(nilai);
  if (tglWaktu !== null) return tglWaktu;

  const isAngka = typeof nilai === 'number'
    || (typeof nilai === 'string' && nilai.trim() !== '' && !Number.isNaN(Number(nilai)));

  if (isAngka) {
    const num = Number(nilai);
    const colStr = String(colName || '').toLowerCase();
    // Kolom tahun (mis. 2025 atau 2026): tampilkan apa adanya tanpa Rp dan tanpa pemisah ribuan
    if (Number.isInteger(num) && num >= 1900 && num <= 2100 && (colStr.includes('tahun') || colStr.includes('thn') || colStr === '')) {
      return String(num);
    }
    // Deteksi musiman / periode finansial: semester_..., kuartal_..., q1_..., q2_...
    const isPeriodeMusiman = /^(semester|kuartal|triwulan|q[1-4]|s[1-2])(_|\b)/i.test(colStr);
    const isNominalBesar = Math.abs(num) >= 100000;
    const isKuantitas = kind === 'quantity' || (kind !== 'money' && KUANTITAS_KEYWORDS.some((k) => colStr.includes(k)));
    const isUang = kind === 'money' || (!isKuantitas && (isKolomUang(colName) || (isPeriodeMusiman && isNominalBesar)));

    if (isUang) {
      return formatNumericCell(nilai, { money: true });
    }
    const isPersen = colStr.includes('persen') || colStr.includes('percent') || colStr.includes('pct');
    if (isPersen) {
      return formatNumericCell(nilai, { percent: true });
    }
    return formatNumericCell(nilai);
  }
  return String(nilai);
}

/** Formatter sumbu Y ringkas (cth: 500 rb, 1,25 jt, 69,8 M, 10 T). */
export function formatCompactAxis(val, isUang = false) {
  if (val === null || val === undefined || Number.isNaN(Number(val))) return '0';
  // Angka sama dengan blok/KPI (formatAngka); "rb" hanya di sumbu karena labelnya sempit.
  return nominalRingkas(val, { uang: isUang, ribuan: true });
}
