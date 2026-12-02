// Review 1.8: nilai kode/nomor bukan besaran. "001234" tampil "1.234" dan nomor rangka 17 digit diberi
// pemisah ribuan bila diperlakukan sebagai angka. Kolom agregat (jumlah_nomor, total_id) dan uang tetap angka.
import { isKolomUang } from './smartInsights.js';

const PENANDA_KODE = new Set([
  'kode', 'kd', 'nomor', 'no', 'id', 'nik', 'npwp', 'telp', 'telepon', 'hp', 'rangka', 'mesin', 'nopol',
  'kodepos', 'rekening', 'norek', 'sku', 'barcode', 'polisi',
]);
const PENANDA_AGREGAT = /(^|_)(jumlah|jml|total|count|banyak|qty|sum|rata|avg|persen|pct)(_|$)/;

export function isKolomKode(colName) {
  const col = String(colName || '').toLowerCase().replace(/[\s.-]+/g, '_');
  if (!col || PENANDA_AGREGAT.test(col) || isKolomUang(col)) return false;
  return col.split('_').some((bagian) => PENANDA_KODE.has(bagian));
}

/** True bila nilai harus tampil apa adanya sebagai teks, bukan diformat sebagai angka. */
export function tampilSebagaiKode(nilai, colName = '', kind = undefined) {
  if (kind === 'money' || kind === 'quantity') return false;
  if (typeof nilai === 'string' && /^0\d+$/.test(nilai.trim())) return true;
  if (typeof nilai !== 'string' && typeof nilai !== 'number' && typeof nilai !== 'bigint') return false;
  return isKolomKode(colName) && /^\d+$/.test(String(nilai).trim());
}
