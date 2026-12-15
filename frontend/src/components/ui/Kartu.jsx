import { bilahHalaman, kartuDaftar, kartuHalaman } from './gaya';

const KELAS = { halaman: kartuHalaman, bilah: bilahHalaman, daftar: kartuDaftar };

// Pembungkus bergaya admin. variasi: halaman (kartu biasa) | bilah (baris alat di atas halaman) | daftar (tabel/daftar).
export default function Kartu({ variasi = 'halaman', as: Elemen = 'div', className = '', children, ...sisa }) {
  const kelas = KELAS[variasi] ?? KELAS.halaman;
  return <Elemen className={className ? `${kelas} ${className}` : kelas} {...sisa}>{children}</Elemen>;
}
