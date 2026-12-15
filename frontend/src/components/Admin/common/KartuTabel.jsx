import KartuDaftar from './KartuDaftar';
import TabelGeser from './TabelGeser';
import PaginationBar from './PaginationBar';
import { kelasTbody, kelasThead, tabelAksiMenempelRingan, tabelKartuHp } from '../../../utils/adminUi';

/**
 * Kartu daftar berisi tabel: kepala, tabel yang bisa digeser, dan penomoran halaman.
 *
 * - `kepala`: sel `<th>` baris judul (lihat KolomUrut). `kolomGrup`: elemen `<colgroup>` opsional.
 * - `children`: baris `<tr>` tbody, ditulis di tiap halaman (isi sel berbeda-beda).
 * - `paginasi`: `{ page, totalPages, onChange, totalItems, pageSize }` (hasil useDaftarTabel); tanpa ini tidak ada bilah halaman.
 * - `menempel`: kolom terakhir (aksi) menempel di kanan. `kartuHp`: baris menjadi kartu di bawah 768 px
 *   (sel perlu data-label). Keduanya opsional karena tidak cocok untuk setiap tabel.
 * `<table>` harus tetap anak langsung TabelGeser: ia mengukur kolom tersembunyi dari elemen itu.
 */
export default function KartuTabel({
  judul, jumlah, total, keterangan, label,
  kepala, kolomGrup, children,
  lebarMin = 'min-w-150', kelasTabel = '', menempel = true, kartuHp = false,
  paginasi, kontainerRef,
}) {
  const kelas = ['w-full', lebarMin, 'text-left', menempel && tabelAksiMenempelRingan, kartuHp && tabelKartuHp, kelasTabel]
    .filter(Boolean).join(' ');
  return (
    <KartuDaftar judul={judul} jumlah={jumlah} total={total} keterangan={keterangan} label={label}>
      <TabelGeser ref={kontainerRef}>
        <table className={kelas}>
          {kolomGrup}
          <thead className={kelasThead}><tr>{kepala}</tr></thead>
          <tbody className={kelasTbody}>{children}</tbody>
        </table>
      </TabelGeser>
      {paginasi && <PaginationBar {...paginasi} />}
    </KartuDaftar>
  );
}
