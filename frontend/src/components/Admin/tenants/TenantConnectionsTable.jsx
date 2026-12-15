import { useCallback, useMemo } from 'react';
import { motion } from 'framer-motion';
import { Loader2, RefreshCw, Trash2, Power } from 'lucide-react';
import EmptyState from '../common/EmptyState';
import KartuTabel from '../common/KartuTabel';
import KolomUrut from '../common/KolomUrut';
import LencanaStatus from '../common/LencanaStatus';
import StatusKoneksi from '../common/StatusKoneksi';
import TeksJeda from '../common/TeksJeda';
import TombolIkon from '../common/TombolIkon';
import useDaftarTabel from '../../../hooks/useDaftarTabel';
import { kelasBaris } from '../../../utils/adminUi';

const PAGE_SIZE = 10; // sinkron dengan DatabaseRegistryTable (ukuran halaman tabel admin)

// Zona waktu data cabang: dasar "tahun ini", "bulan lalu", dan "hari ini" pada chat.
const ZONA_WAKTU = [
  { value: 'Asia/Jakarta', label: 'WIB · Jakarta' },
  { value: 'Asia/Makassar', label: 'WITA · Makassar' },
  { value: 'Asia/Jayapura', label: 'WIT · Jayapura' },
];

function aksesPemetaan(tenant) {
  if (!tenant.is_active) return { label: 'Pemetaan dijeda', canEnable: false };
  const blockers = [];
  if (tenant.company_active === false) blockers.push('perusahaan');
  if (tenant.branch_active === false) blockers.push('cabang');
  if (tenant.db_connection_active === false) blockers.push('database');
  if (blockers.length) return { label: `${blockers.join(' + ')} dijeda`, canEnable: false };
  return { label: 'Aktif', canEnable: true };
}

function alasanAktifkan(tenant) {
  if (tenant.company_active === false) return 'Aktifkan perusahaan induk terlebih dahulu';
  if (tenant.branch_active === false) return 'Aktifkan cabang terlebih dahulu';
  if (tenant.db_connection_active === false) return 'Aktifkan database registry terlebih dahulu';
  return '';
}

/**
 * Tabel relasi cabang ↔ database (sub-tab "Koneksi" di TenantsTab).
 * Presentational: menerima data + callback; sorting, pagination & render murni di sini —
 * aksi (refresh skema, putus koneksi) tetap di TenantsTab.
 */
export default function TenantConnectionsTable({
  tenants,
  debouncedSearch,
  dbStatus,
  introspecting,
  processingKey,
  onRefreshSchema,
  onToggleActive,
  onDisconnect,
  onChangeZona,
}) {
  const nilaiCari = useCallback((t) => [t.branch_code, t.db_name_label, t.db_host, t.db_port], []);
  const aksesKolom = useMemo(() => ({
    status: (t) => dbStatus[String(t.db_connection_id)]?.status || '',
    access: (t) => aksesPemetaan(t).label,
  }), [dbStatus]);
  const { urutan, ubahUrutan, disaring, hasil, paginasi } = useDaftarTabel({
    items: tenants, cari: debouncedSearch, nilaiCari, akses: aksesKolom,
    urutanAwal: { key: 'branch_code', direction: 'asc' }, ukuranHalaman: PAGE_SIZE,
  });

  if (disaring.length === 0) {
    return (
      <EmptyState variant="plug"
        title="Belum ada koneksi"
        description='Klik "Hubungkan" di kanan atas untuk menghubungkan cabang ke database.' />
    );
  }

  return (
    <KartuTabel
      judul="Pemetaan cabang" jumlah={disaring.length} total={tenants.length}
      keterangan={`Satu cabang memakai satu database · ${PAGE_SIZE} per halaman`}
      kartuHp paginasi={paginasi}
      kepala={(
        <>
          <KolomUrut kunci="branch_code" urutan={urutan} onUrut={ubahUrutan}>Cabang</KolomUrut>
          <KolomUrut kunci="db_name_label" urutan={urutan} onUrut={ubahUrutan}>Database</KolomUrut>
          <KolomUrut kunci="access" urutan={urutan} onUrut={ubahUrutan} lebar="w-40">Akses &amp; koneksi</KolomUrut>
          <KolomUrut kunci="zona_waktu_data" urutan={urutan} onUrut={ubahUrutan} lebar="w-36">
            <span title="Dasar frasa waktu relatif pada chat, seperti tahun ini dan bulan lalu">Zona waktu</span>
          </KolomUrut>
          <th className="p-3 w-28 text-right pr-4">Aksi</th>
        </>
      )}
    >
      {hasil.items.map((t, idx) => {
        const akses = aksesPemetaan(t);
        const sibuk = processingKey === t.branch_code;
        const zona = t.zona_waktu_data || 'Asia/Jakarta';
        const pilihan = ZONA_WAKTU.some(z => z.value === zona) ? ZONA_WAKTU : [...ZONA_WAKTU, { value: zona, label: zona }];
        return (
          <motion.tr key={t.branch_code} initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ delay: idx * 0.03 }} className={kelasBaris}>
            <td className="p-3 font-mono text-xs font-medium text-ink">{t.branch_code}</td>
            <td className="p-3 text-sm text-body">
              <TeksJeda className="block max-w-56" teks={t.db_name_label} />
              <TeksJeda className="mt-1 block max-w-56 text-xs text-muted" teks={`${t.db_host}:${t.db_port}`} />
            </td>
            <td data-label="Akses &amp; koneksi" className="p-3">
              {akses.label === 'Aktif' ? (
                <LencanaStatus tone="ok" title="Pemetaan, cabang, perusahaan, dan database registry aktif">Aktif</LencanaStatus>
              ) : (
                <LencanaStatus tone="netral" title={akses.label === 'Pemetaan dijeda' ? 'Pemetaan tetap tersimpan; chat tidak dapat menggunakannya' : `Akses terhenti karena ${akses.label}`}>
                  {akses.label}
                </LencanaStatus>
              )}
              <div className="mt-1.5"><StatusKoneksi status={dbStatus[String(t.db_connection_id)]?.status} /></div>
            </td>
            <td data-label="Zona waktu data" className="p-3">
              <select value={zona} onChange={e => onChangeZona(t, e.target.value)}
                disabled={processingKey === `zona:${t.branch_code}`}
                aria-label={`Zona waktu data ${t.branch_code}`}
                className="min-h-11 w-full rounded-md border border-hairline bg-surface px-2 text-xs text-ink focus-visible:ring-2 focus-visible:ring-primary/40 disabled:opacity-60">
                {pilihan.map(z => <option key={z.value} value={z.value}>{z.label}</option>)}
              </select>
            </td>
            <td className="p-3">
              <div className="flex justify-end items-center gap-0.5">
                <TombolIkon ukuran="sedang" nada={t.is_active ? 'bahaya' : 'sukses'} onClick={() => onToggleActive(t)}
                  disabled={sibuk || (!t.is_active && !aksesPemetaan({ ...t, is_active: true }).canEnable)}
                  title={t.is_active ? 'Jeda pemetaan cabang' : alasanAktifkan(t) || 'Aktifkan pemetaan cabang'}
                  aria-label={t.is_active ? `Jeda pemetaan ${t.branch_code}` : `Aktifkan pemetaan ${t.branch_code}`}>
                  {sibuk ? <Loader2 size={15} className="animate-spin" /> : <Power size={15} aria-hidden="true" />}
                </TombolIkon>
                <TombolIkon ukuran="sedang" nada="primer" onClick={() => onRefreshSchema(t)} disabled={introspecting === t.branch_code}
                  title="Perbarui Skema" aria-label={`Perbarui skema ${t.branch_code}`}>
                  {introspecting === t.branch_code ? <Loader2 size={15} className="animate-spin" /> : <RefreshCw size={15} />}
                </TombolIkon>
                <TombolIkon ukuran="sedang" nada="bahaya" onClick={() => onDisconnect(t)} disabled={sibuk} title="Putuskan" aria-label={`Putuskan ${t.branch_code}`}>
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
