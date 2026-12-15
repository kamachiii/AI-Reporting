import KepalaDaftar from './KepalaDaftar';
import { kartuDaftar } from '../../../utils/adminUi';

// Kartu daftar bergaya Log: bingkai + kepala (judul, jumlah, keterangan, aksi) + isi. Dasar KartuTabel dan daftar
// non-tabel seperti Error & Alert dan Log. Tanpa `judul`, kartu dirender tanpa kepala. Atribut lain (aria-busy, dst.)
// diteruskan ke `<section>`.
export default function KartuDaftar({ judul, jumlah, total, keterangan, aksi, label, className = '', children, ...sisa }) {
  return (
    <section aria-label={label} className={`${kartuDaftar} ${className}`} {...sisa}>
      {judul && <KepalaDaftar judul={judul} jumlah={jumlah} total={total} keterangan={keterangan} aksi={aksi} />}
      {children}
    </section>
  );
}
