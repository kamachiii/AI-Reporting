import { motion } from 'framer-motion';
import { Loader2, Trash2, Pencil, Eye, Power } from 'lucide-react';
import EmptyState from '../common/EmptyState';
import KartuTabel from '../common/KartuTabel';
import KolomUrut from '../common/KolomUrut';
import LencanaStatus from '../common/LencanaStatus';
import MenuAksi from '../common/MenuAksi';
import TombolIkon from '../common/TombolIkon';
import { kelasBaris } from '../../../utils/adminUi';

/**
 * Sub-tabel perusahaan.
 * Status = badge pasif (informasi saja). Aksi aktif/nonaktif pindah ke
 * menu ⋮ dengan konfirmasi di level tab — tidak ada lagi toggle
 * satu-klik yang mengubah banyak cabang sekaligus.
 */
export default function CompaniesTable({
  paginatedCompanies, filteredCount, totalCount, paginasi,
  sortConfig, onSort,
  processingCode, onToggleRequest, onEdit, onDelete, onViewDetail,
}) {
  if (filteredCount === 0) {
    return (
      <EmptyState
        variant="box"
        title="Belum ada perusahaan"
        description='Klik "Tambah Perusahaan" di kanan atas untuk mendaftarkan perusahaan pertama.'
      />
    );
  }

  return (
    <KartuTabel
      judul="Perusahaan" jumlah={filteredCount} total={totalCount}
      keterangan={`${paginasi.pageSize} perusahaan per halaman · urutkan lewat judul kolom`}
      lebarMin="min-w-[640px]" paginasi={paginasi}
      kepala={(
        <>
          <KolomUrut kunci="code" urutan={sortConfig} onUrut={onSort} lebar="w-24">Kode</KolomUrut>
          <KolomUrut kunci="name" urutan={sortConfig} onUrut={onSort}>Nama</KolomUrut>
          <th className="p-3">Alamat</th>
          <KolomUrut kunci="is_active" urutan={sortConfig} onUrut={onSort} lebar="w-28">Status</KolomUrut>
          <th className="p-3 w-44">Aksi</th>
        </>
      )}
    >
      {paginatedCompanies.map((c, idx) => {
        const isProcessing = processingCode === c.code;
        return (
          <motion.tr key={c.code} initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: idx * 0.03 }} className={kelasBaris}>
            <td className="p-3 font-mono text-xs font-medium text-ink">{c.code}</td>
            <td className="p-3 text-body text-sm">
              <span className="block max-w-[16rem] break-words [overflow-wrap:anywhere]">{c.name}</span>
            </td>
            <td className="p-3 text-muted text-sm">
              <span className="block max-w-[18rem] break-words [overflow-wrap:anywhere]">{c.address || '-'}</span>
            </td>
            <td className="p-3">
              {isProcessing ? (
                <span className="inline-flex items-center gap-1.5 text-muted text-xs"><Loader2 size={14} className="animate-spin" /> Memproses…</span>
              ) : (
                <LencanaStatus tone={c.is_active ? 'ok' : 'bad'}>{c.is_active ? 'Aktif' : 'Nonaktif'}</LencanaStatus>
              )}
            </td>
            <td className="p-3">
              <div className="flex items-center gap-1">
                <TombolIkon nada="primer" onClick={() => onViewDetail(c)} disabled={isProcessing} title="Lihat Detail" aria-label={`Lihat detail ${c.code}`}>
                  <Eye size={16} />
                </TombolIkon>
                <TombolIkon onClick={() => onEdit(c)} disabled={isProcessing} title="Edit" aria-label={`Edit ${c.code}`}>
                  <Pencil size={15} />
                </TombolIkon>
                <MenuAksi
                  label={`Aksi lainnya untuk ${c.code}`}
                  disabled={isProcessing}
                  item={[
                    { teks: c.is_active ? 'Nonaktifkan…' : 'Aktifkan…', ikon: Power, nada: c.is_active ? 'bahaya' : 'sukses', onPilih: () => onToggleRequest(c) },
                    { teks: 'Hapus…', ikon: Trash2, nada: 'bahaya', onPilih: () => onDelete(c.code) },
                  ]}
                />
              </div>
            </td>
          </motion.tr>
        );
      })}
    </KartuTabel>
  );
}
