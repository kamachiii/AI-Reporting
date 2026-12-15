import { useState } from 'react';
import ResourceError from './common/ResourceError';
import RingkasanKuota from './kuota/RingkasanKuota';
import RiwayatPemakaian from './kuota/RiwayatPemakaian';
import DetailCabangKuota from './kuota/DetailCabangKuota';
import DialogResetKuota from './kuota/DialogResetKuota';
import FilterCakupanKuota from './kuota/FilterCakupanKuota';
import TabHalamanKuota from './kuota/TabHalamanKuota';
import useKuotaCabang from './kuota/useKuotaCabang';
import TombolMuatUlang from './common/TombolMuatUlang';
import { KerangkaKuota } from './common/KerangkaAdmin';

const HALAMAN = [
  { id: 'saat-ini', label: 'Kuota saat ini', deskripsi: 'Jendela berjalan, sisa kuota, dan masa langganan' },
  { id: 'riwayat', label: 'Riwayat pemakaian', deskripsi: 'Pemakaian pada rentang waktu yang dipilih' },
];

export default function AIQuotasPage() {
  const {
    tenants, selectedTenant, draft, section, loading, loadError, saving, resetting, message, formError, confirmReset,
    filterPerusahaan, filterCabang, dalamCakupan, kodeCabangRiwayat, pilihanPerusahaan, pilihanCabang,
    reloadTenants, kembaliKeRingkasan, ubahPerusahaan, setFilterCabang, aturUlangFilter, selectTenant, pilihSeksi,
    setField, handleSave, handleReset, mintaReset, setConfirmReset,
  } = useKuotaCabang();
  const [halaman, setHalaman] = useState('saat-ini');

  if (loading && tenants.length === 0) {
    return <KerangkaKuota />;
  }

  if (loadError && tenants.length === 0) {
    return <ResourceError title="Data kuota belum dapat dimuat" description={loadError} onRetry={reloadTenants} busy={loading} />;
  }

  if (tenants.length === 0) {
    return <section className="rounded-lg border border-dashed border-hairline bg-surface px-5 py-10 text-center">
      <h3 className="font-serif text-xl text-ink">Belum ada cabang</h3>
      <p className="mt-2 text-sm text-muted">Cabang yang dapat diatur akan muncul di sini.</p>
      {loadError && <p role="alert" className="mt-4 text-sm text-error">{loadError}</p>}
      <TombolMuatUlang onClick={reloadTenants} sibuk={loading} className="mt-4" />
    </section>;
  }

  return (
    <div className="space-y-5">
      {!selectedTenant && <TabHalamanKuota halaman={halaman} onPilih={setHalaman} daftar={HALAMAN} />}

      {!selectedTenant && <FilterCakupanKuota
        filterPerusahaan={filterPerusahaan}
        filterCabang={filterCabang}
        pilihanPerusahaan={pilihanPerusahaan}
        pilihanCabang={pilihanCabang}
        onPerusahaan={ubahPerusahaan}
        onCabang={setFilterCabang}
        onAturUlang={aturUlangFilter}
      />}

      {loadError && <ResourceError title="Data pemakaian belum berhasil diperbarui" stale description={loadError} onRetry={reloadTenants} busy={loading} />}

      {!selectedTenant && <div id="panel-kuota" role="tabpanel" aria-labelledby={`tab-kuota-${halaman}`} className="min-w-0">
        {halaman === 'saat-ini' && <RingkasanKuota tenants={dalamCakupan} onKelola={selectTenant} />}
        {halaman === 'riwayat' && (dalamCakupan.length > 0
          ? <RiwayatPemakaian kodeCabang={kodeCabangRiwayat} />
          : <p className="rounded-xl border border-dashed border-hairline bg-surface px-5 py-10 text-center text-sm text-muted">Tidak ada cabang dalam cakupan ini. Ubah pilihan perusahaan atau cabang.</p>)}
      </div>}

      {selectedTenant && <DetailCabangKuota
        tenant={selectedTenant}
        section={section}
        draft={draft}
        formError={formError}
        message={message}
        saving={saving}
        resetting={resetting}
        onKembali={kembaliKeRingkasan}
        onPilihSeksi={pilihSeksi}
        setField={setField}
        onSimpan={handleSave}
        onMulaiReset={mintaReset}
      />}

      <DialogResetKuota terbuka={confirmReset} tenant={selectedTenant} message={message} resetting={resetting} onTutup={() => setConfirmReset(false)} onReset={handleReset} />
    </div>
  );
}
