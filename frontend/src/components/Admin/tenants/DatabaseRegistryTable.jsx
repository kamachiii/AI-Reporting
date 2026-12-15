import { useCallback, useMemo } from 'react';
import { motion } from 'framer-motion';
import { Loader2, Wifi, Pencil, Trash2, Power } from 'lucide-react';
import EmptyState from '../common/EmptyState';
import KartuTabel from '../common/KartuTabel';
import KolomUrut from '../common/KolomUrut';
import LencanaStatus from '../common/LencanaStatus';
import StatusKoneksi from '../common/StatusKoneksi';
import TeksJeda from '../common/TeksJeda';
import TombolIkon from '../common/TombolIkon';
import useDaftarTabel from '../../../hooks/useDaftarTabel';
import { kelasBaris } from '../../ui/gaya';
import Tombol from '../../ui/Tombol';
import { namaEngine } from '../../../utils/teksAdmin';
import { alasanHakAkun } from '../../../utils/databaseSourceForm';

const PAGE_SIZE = 10; // sinkron dengan TenantConnectionsTable (ukuran halaman tabel admin)

/**
 * Tabel registry database (sub-tab "Database" di TenantsTab).
 * Presentational: menerima data + callback; filter, sorting, pagination, dan
 * render murni ada di sini — CRUD tetap di TenantsTab.
 */
export default function DatabaseRegistryTable({
  connections,
  tenants,
  debouncedSearch,
  dbStatus,
  testingId,
  processingKey,
  onTest,
  onEdit,
  onDelete,
  onToggleActive,
}) {
  const usedByMap = useMemo(() => {
    const m = {};
    tenants.forEach(t => { m[t.db_connection_id] = (m[t.db_connection_id] || 0) + 1; });
    return m;
  }, [tenants]);

  const nilaiCari = useCallback((c) => [c.name, c.db_host, c.db_name, c.db_engine || 'postgresql'], []);
  const akses = useMemo(() => ({
    is_active: (c) => c.is_active,
    connection: (c) => dbStatus[String(c.id)]?.status || '',
  }), [dbStatus]);
  const { urutan, ubahUrutan, disaring, hasil, paginasi } = useDaftarTabel({
    items: connections, cari: debouncedSearch, nilaiCari, akses,
    urutanAwal: { key: 'name', direction: 'asc' }, ukuranHalaman: PAGE_SIZE,
  });

  if (disaring.length === 0) {
    return (
      <EmptyState variant="plug"
        title="Belum ada database terdaftar"
        description='Klik "Daftarkan Database" di kanan atas untuk mulai.' />
    );
  }

  return (
    <KartuTabel
      judul="Database" jumlah={disaring.length} total={connections.length}
      keterangan={`Daftarkan koneksi database, lalu petakan ke cabang yang memakainya · ${PAGE_SIZE} per halaman`}
      kartuHp paginasi={paginasi}
      kepala={(
        <>
          <KolomUrut kunci="name" urutan={urutan} onUrut={ubahUrutan}>Nama</KolomUrut>
          <KolomUrut kunci="db_name" urutan={urutan} onUrut={ubahUrutan}>Database</KolomUrut>
          <KolomUrut kunci="is_active" urutan={urutan} onUrut={ubahUrutan} lebar="w-32">Penggunaan</KolomUrut>
          <KolomUrut kunci="connection" urutan={urutan} onUrut={ubahUrutan} lebar="w-32">Koneksi</KolomUrut>
          <th className="p-3 w-28 text-right pr-4">Aksi</th>
        </>
      )}
    >
      {hasil.items.map((c, idx) => {
        const st = dbStatus[String(c.id)];
        const sibuk = processingKey === `db-${c.id}`;
        return (
          <motion.tr key={c.id} initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ delay: idx * 0.03 }} className={kelasBaris}>
            <td className="p-3 text-sm font-medium">
              <span className="block min-w-28 max-w-64 wrap-break-word" title={c.name}>{c.name}</span>
              <TeksJeda className="mt-1 block max-w-64 text-xs font-normal text-muted" teks={`${c.db_host}:${c.db_port}`} />
            </td>
            <td data-label="Database" className="p-3 text-sm text-body">
              <TeksJeda className="block max-w-64 max-md:min-w-0" teks={c.db_name} />
              <span className="block mt-1 text-xs text-muted">{namaEngine(c.db_engine)}</span>
            </td>
            <td data-label="Penggunaan" className="p-3">
              <LencanaStatus tone={c.is_active ? 'ok' : 'bad'}>{c.is_active ? 'Boleh dipakai' : 'Dijeda'}</LencanaStatus>
              <span className="mt-1 block text-xs text-muted">Dipakai {(usedByMap[c.id] ?? c.used_by ?? 0)} cabang</span>
            </td>
            <td data-label="Koneksi" className="p-3 min-w-28" title={st?.message || ''}>
              <div className="space-y-1">
                <StatusKoneksi status={st?.status} />
                {st?.status === 'connected' && (
                  <>
                    <p className="text-xs text-muted">{st.vanna_ready ? 'Skema dan preflight siap' : st.permissions_ready === undefined ? 'Kesiapan belum tercatat' : st.account_requirement === 'select_only' ? 'Pakai akun SELECT-only' : !st.permissions_ready ? 'Izin baca perlu diperiksa' : !st.preflight_ready ? 'Preflight belum siap' : !st.schema_loaded ? 'Skema belum dimuat atau perlu diperbarui' : 'Kesiapan belum tercatat'}</p>
                    {alasanHakAkun(st).length > 0 && (
                      <details className="text-xs text-warning">
                        <summary className="cursor-pointer select-none whitespace-nowrap">{alasanHakAkun(st).length} hak berlebih</summary>
                        <ul className="mt-1 list-disc space-y-0.5 pl-4" aria-label={`Hak berlebih akun ${c.name}`}>
                          {alasanHakAkun(st).map(alasan => <li key={alasan}>{alasan}</li>)}
                        </ul>
                      </details>
                    )}
                    {Array.isArray(st.readiness_issues) && st.readiness_issues.length > 0 && (
                      <ul className="max-w-xs list-disc space-y-0.5 pl-4 text-xs text-error" aria-label={`Rincian kesiapan ${c.name}`}>
                        {st.readiness_issues.map(issue => <li key={issue}>{issue}</li>)}
                      </ul>
                    )}
                  </>
                )}
              </div>
              <div className="mt-2">
                <Tombol ukuran="kecil" type="button" onClick={() => onTest(c)} disabled={testingId === c.id} aria-label={`Uji koneksi ${c.name}`} className="min-h-9">
                  {testingId === c.id ? <Loader2 size={14} className="animate-spin" aria-hidden="true" /> : <Wifi size={14} aria-hidden="true" />}
                  Uji koneksi
                </Tombol>
              </div>
            </td>
            <td className="p-3">
              <div className="flex justify-end gap-0.5">
                <TombolIkon ukuran="sedang" nada={c.is_active ? 'bahaya' : 'sukses'} onClick={() => onToggleActive(c)} disabled={sibuk}
                  title={c.is_active ? 'Jeda penggunaan database' : 'Aktifkan penggunaan database'}
                  aria-label={c.is_active ? `Jeda database ${c.name}` : `Aktifkan database ${c.name}`}>
                  {sibuk ? <Loader2 size={15} className="animate-spin" /> : <Power size={15} aria-hidden="true" />}
                </TombolIkon>
                <TombolIkon ukuran="sedang" onClick={event => onEdit(c, event.currentTarget)} title="Edit" aria-label={`Edit ${c.name}`}>
                  <Pencil size={15} />
                </TombolIkon>
                <TombolIkon ukuran="sedang" nada="bahaya" onClick={() => onDelete(c)} disabled={sibuk} title="Hapus" aria-label={`Hapus ${c.name}`}>
                  {sibuk ? <Loader2 size={15} className="animate-spin" /> : <Trash2 size={15} />}
                </TombolIkon>
              </div>
            </td>
          </motion.tr>
        );
      })}
    </KartuTabel>
  );
}
