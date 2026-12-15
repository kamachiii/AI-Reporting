import { motion } from 'framer-motion';
import { Loader2, Trash2, Pencil, Link, Database, Wifi, Eye, Power, Unlink } from 'lucide-react';
import { notify } from '../../../utils/notification';
import EmptyState from '../common/EmptyState';
import KartuTabel from '../common/KartuTabel';
import KolomUrut from '../common/KolomUrut';
import LencanaStatus from '../common/LencanaStatus';
import MenuAksi from '../common/MenuAksi';
import StatusKoneksi from '../common/StatusKoneksi';
import TombolIkon from '../common/TombolIkon';
import { kelasBaris, tombolSekunderKecil } from '../../../utils/adminUi';

/**
 * Sub-tabel cabang.
 * Kolom: Status cabang (badge pasif) + Database (nama registry yang dipilih
 * + status koneksi nyata). Aksi: hubungkan DB, menu ⋮ (detail/edit/status/
 * hapus). Toggle status cabang memakai endpoint khusus + konfirmasi di tab.
 */
export default function BranchesTable({
  paginatedBranches, filteredBranches, totalCount, companiesByCode,
  connectionStatus, tenantData, dbConnectionsById, paginasi,
  sortConfig, onSort,
  processingCode,
  onTestConnection, onConnectDb, onDisconnectDb,
  onViewDetail, onEditBranch, onDeleteBranch,
  onToggleStatusRequest,
}) {
  if (paginatedBranches.length === 0) {
    return (
      <EmptyState
        variant="plug"
        title="Belum ada cabang"
        description='Klik "Tambah Cabang" di kanan atas untuk mendaftarkan cabang pertama. Cabang terhubung database lewat panel Database Terdaftar di bawah.'
      />
    );
  }

  return (
    <KartuTabel
      judul="Cabang / Dealer" jumlah={filteredBranches.length} total={totalCount}
      keterangan={`${paginasi.pageSize} cabang per halaman · urutkan lewat judul kolom`}
      lebarMin="min-w-[900px]" paginasi={paginasi}
      kepala={(
        <>
          <KolomUrut kunci="code" urutan={sortConfig} onUrut={onSort} lebar="w-24">Kode</KolomUrut>
          <KolomUrut kunci="name" urutan={sortConfig} onUrut={onSort}>Nama Cabang</KolomUrut>
          <KolomUrut kunci="company_code" urutan={sortConfig} onUrut={onSort}>Perusahaan</KolomUrut>
          <KolomUrut kunci="status_branch" urutan={sortConfig} onUrut={onSort} lebar="w-28">Status</KolomUrut>
          <KolomUrut kunci="db" urutan={sortConfig} onUrut={onSort} lebar="min-w-[180px]">Database</KolomUrut>
          <th className="p-3 w-80 text-right pr-5">Aksi</th>
        </>
      )}
    >
      {paginatedBranches.map((b, idx) => {
        const isProcessing = processingCode === b.code;
        const tenant = tenantData[b.code];
        const companyIsActive = companiesByCode[b.company_code]?.is_active !== false;
        const dbLabel = tenant ? (dbConnectionsById[tenant.db_connection_id]?.name || tenant.db_name_label || `#${tenant.db_connection_id}`) : null;
        const bisaGantiDb = !isProcessing && companyIsActive && b.is_active;

        return (
          <motion.tr key={b.code} initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: idx * 0.03 }} className={`relative ${kelasBaris}`}>
            <td className="p-3 font-mono text-xs font-medium text-ink">{b.code}</td>
            <td className="p-3 text-body text-sm">
              <span className="block max-w-[16rem] break-words [overflow-wrap:anywhere]">{b.name}</span>
            </td>
            <td className="p-3 text-muted text-sm">
              <span className="block max-w-[16rem] break-words [overflow-wrap:anywhere]">{companiesByCode[b.company_code]?.name || b.company_code}</span>
            </td>

            <td className="p-3">
              {isProcessing ? (
                <span className="inline-flex items-center gap-1.5 text-muted text-xs"><Loader2 size={13} className="animate-spin" /> Memproses…</span>
              ) : !companyIsActive ? (
                <LencanaStatus tone="netral" title={b.is_active ? 'Status cabang aktif, tetapi perusahaan induk dijeda' : 'Status cabang dan perusahaan induk nonaktif'}>
                  {b.is_active ? 'Perusahaan dijeda' : 'Cabang & perusahaan nonaktif'}
                </LencanaStatus>
              ) : (
                <LencanaStatus tone={b.is_active ? 'ok' : 'bad'}>{b.is_active ? 'Aktif' : 'Nonaktif'}</LencanaStatus>
              )}
            </td>

            <td className="p-3">
              {tenant ? (
                <div className="flex flex-col items-start gap-1">
                  <span className="block max-w-[16rem] min-w-0 break-words text-sm text-body font-medium [overflow-wrap:anywhere]">{dbLabel}</span>
                  <StatusKoneksi status={connectionStatus[b.code]} />
                </div>
              ) : (
                <button type="button" onClick={() => onConnectDb(b)} disabled={!bisaGantiDb}
                  title={!companyIsActive ? 'Aktifkan perusahaan induk terlebih dahulu' : !b.is_active ? 'Aktifkan cabang terlebih dahulu' : 'Hubungkan database'}
                  className="inline-flex min-h-11 items-center gap-1.5 whitespace-nowrap rounded-md border border-primary/30 px-3 py-2 text-sm text-primary transition-colors hover:bg-primary/5 focus-visible:ring-2 focus-visible:ring-primary/40 disabled:opacity-50">
                  <Link size={12} aria-hidden="true" /> Hubungkan Database
                </button>
              )}
            </td>

            <td className="p-3">
              <div className="flex justify-end gap-1">
                {tenant && (
                  <>
                    <button type="button"
                      onClick={async () => {
                        const result = await onTestConnection(b.code);
                        if (result.status === 'connected') notify.success('Koneksi berhasil!');
                        else notify.error(`Koneksi gagal: ${result.message || ''}`);
                      }}
                      disabled={isProcessing}
                      className={tombolSekunderKecil}
                      aria-label={`Uji koneksi ${b.code}`}
                    >
                      <Wifi size={14} aria-hidden="true" /> Uji koneksi
                    </button>
                    <TombolIkon nada="primer" onClick={() => onConnectDb(b)} disabled={!bisaGantiDb}
                      title={!companyIsActive ? 'Aktifkan perusahaan induk sebelum mengganti database' : !b.is_active ? 'Aktifkan cabang sebelum mengganti database' : 'Ganti Database'}
                      aria-label={`Ganti database ${b.code}`}>
                      <Database size={16} />
                    </TombolIkon>
                    {onDisconnectDb && (
                      <TombolIkon nada="bahaya" onClick={() => onDisconnectDb(b)} disabled={isProcessing}
                        title="Putuskan Koneksi Database" aria-label={`Putuskan koneksi database ${b.code}`}>
                        <Unlink size={16} />
                      </TombolIkon>
                    )}
                  </>
                )}
                <MenuAksi
                  label={`Aksi lainnya untuk ${b.code}`}
                  lebar={192}
                  item={[
                    { teks: 'Lihat Detail', ikon: Eye, onPilih: () => onViewDetail(b) },
                    { teks: 'Edit Cabang', ikon: Pencil, onPilih: () => onEditBranch(b) },
                    { teks: b.is_active ? 'Nonaktifkan Cabang…' : 'Aktifkan Cabang…', ikon: Power, nada: b.is_active ? 'bahaya' : 'biasa', nadaIkon: b.is_active ? 'bahaya' : 'sukses', onPilih: () => onToggleStatusRequest(b) },
                    { teks: 'Putuskan Koneksi DB…', ikon: Unlink, nada: 'bahaya', tampil: !!(tenant && onDisconnectDb), onPilih: () => onDisconnectDb(b) },
                    { teks: 'Hapus Cabang…', ikon: Trash2, nada: 'bahaya', onPilih: () => onDeleteBranch(b.code) },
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
