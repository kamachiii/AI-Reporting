import { labelKunci } from '../../../utils/formatBlok';
import { formatTanggalWaktu } from '../jawaban/formatJawaban';

/**
 * Isi sel tabel yang bukan metrik. Tanggal lengkap (2026-06-10) tampil sebagai tanggalnya, bukan bulannya;
 * bulan dan kolom berperiode bulan tetap diringkas ("Jan", "Mar 2023") seperti label sumbu grafik.
 */
export function selKunci(nilai, nama, meta = {}) {
  if (meta[nama]?.period_unit !== 'month') {
    const tanggal = formatTanggalWaktu(nilai);
    if (tanggal !== null) return tanggal;
  }
  return labelKunci(nilai, nama);
}
