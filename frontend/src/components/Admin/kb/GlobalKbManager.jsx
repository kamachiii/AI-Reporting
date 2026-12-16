import { useState, useMemo } from 'react';
import useGlobalKb, { PAGE_SIZE } from './useGlobalKb';
import useFormItemKb from './useFormItemKb';
import { urutBerikut, urutkanItemKb, rentangHalaman } from '../../../utils/globalKb';
import GlobalKbKepala from './GlobalKbKepala';
import GlobalKbToolbar from './GlobalKbToolbar';
import GlobalKbTabel from './GlobalKbTabel';
import GlobalKbPaginasi from './GlobalKbPaginasi';
import GlobalKbFormModal from './GlobalKbFormModal';
import GlobalKbHapusModal from './GlobalKbHapusModal';

// Panel Global Knowledge Base (aturan, kamus skema, contoh SQL lintas-tenant). Induk memegang filter, halaman, dan
// urutan; daftar dimuat useGlobalKb, form dan dialog hapus diurus useFormItemKb, tampilannya dipecah per bagian layar.
export default function GlobalKbManager() {
  // Filters & Pagination
  const [search, setSearch] = useState('');
  const [kindFilter, setKindFilter] = useState(''); // '' | 'text' | 'example'
  const [page, setPage] = useState(1);

  // Data list & stats (dimuat ulang tiap filter berubah)
  const { items, total, stats, galatStats, loading, statsLoading, muatUlang, buatItem, ubahItem, hapusItem } = useGlobalKb({
    kindFilter,
    search,
    page,
  });

  const form = useFormItemKb({ buatItem, ubahItem, hapusItem, muatUlang });

  const [sortConfig, setSortConfig] = useState({ key: 'id', direction: 'desc' });
  const handleSort = (key) => setSortConfig((cfg) => urutBerikut(cfg, key));
  const sortedItems = useMemo(() => urutkanItemKb(items, sortConfig), [items, sortConfig]);

  // Kirim pencarian: kata kunci sudah ikut ke pemuatan lewat efek useGlobalKb, jadi dari halaman lain cukup kembali ke
  // halaman 1 (efek memuatnya; memanggil muatUlang dengan halaman lama hanya menambah permintaan yang salah).
  // Di halaman 1 tidak ada yang berubah, jadi muat ulang langsung.
  const handleSearchSubmit = (e) => {
    e.preventDefault();
    if (page === 1) muatUlang();
    else setPage(1);
  };

  const pilihJenis = (nilai) => {
    setKindFilter(nilai);
    setPage(1);
  };

  const bersihkanCari = () => {
    setSearch('');
    setPage(1);
  };

  const { dari, sampai, totalHalaman } = rentangHalaman(page, total, PAGE_SIZE);

  return (
    <div className="bg-surface rounded-xl border border-hairline shadow-kartu overflow-hidden">
      <div>
        <GlobalKbKepala onTambah={form.bukaTambah} />
        <GlobalKbToolbar
          stats={stats}
          statsLoading={statsLoading}
          galatStats={galatStats}
          kindFilter={kindFilter}
          onJenis={pilihJenis}
          search={search}
          onSearch={setSearch}
          onCari={handleSearchSubmit}
          onBersihkan={bersihkanCari}
        />
        <GlobalKbTabel
          loading={loading}
          items={items}
          sortedItems={sortedItems}
          search={search}
          kindFilter={kindFilter}
          sortConfig={sortConfig}
          onSort={handleSort}
          onUbah={form.bukaUbah}
          onHapus={form.mintaHapus}
        />
        <GlobalKbPaginasi
          page={page}
          total={total}
          totalPages={totalHalaman}
          dari={dari}
          sampai={sampai}
          setPage={setPage}
        />
        <GlobalKbFormModal
          open={form.showItemForm}
          onClose={form.tutupForm}
          saving={form.formSaving}
          editingItem={form.editingItem}
          values={form.formValues}
          onChange={form.ubahIsian}
          onSubmit={form.simpan}
        />
        <GlobalKbHapusModal
          id={form.deletingId}
          idJudul={form.idHapus}
          onClose={form.batalHapus}
          onHapus={form.hapus}
        />
      </div>
    </div>
  );
}
