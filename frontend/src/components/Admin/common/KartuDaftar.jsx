import KepalaDaftar from './KepalaDaftar';
import Kartu from '../../ui/Kartu';

// Kartu daftar bergaya Log: bingkai + kepala (judul, jumlah, keterangan, aksi) + isi. Dasar KartuTabel dan daftar
// non-tabel seperti Error & Alert dan Log. Tanpa `judul`, kartu dirender tanpa kepala. Atribut lain (aria-busy, dst.)
// diteruskan ke `<section>`.
export default function KartuDaftar({ judul, jumlah, total, keterangan, aksi, label, className = '', children, ...sisa }) {
  return (
    <Kartu as="section" variasi="daftar" aria-label={label} className={className} {...sisa}>
      {judul && <KepalaDaftar judul={judul} jumlah={jumlah} total={total} keterangan={keterangan} aksi={aksi} />}
      {children}
    </Kartu>
  );
}
