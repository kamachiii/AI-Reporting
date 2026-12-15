import { useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { Database } from 'lucide-react';

import { api } from '../../../services/api';
import { pesanGalatApi } from '../../../utils/katalogData';
import PemilihData from '../common/PemilihData';
import TabGaris from '../common/TabGaris';
import { bilahHalaman, kelasPemilihHalaman, namaEngine } from '../../../utils/adminUi';
import ResourceError from '../common/ResourceError';
import DatasetPanel from './DatasetPanel';
import DeskripsiPanel from './DeskripsiPanel';
import KesiapanPanel from './KesiapanPanel';
import RelasiPanel from './RelasiPanel';
import SalinPanel from './SalinPanel';
import UjiSilangPanel from './UjiSilangPanel';
import UsulanPanel from './UsulanPanel';
import AlurAkses from '../kategori/AlurAkses';

const BAGIAN = [
  { id: 'dataset', label: 'Dataset & metrik' },
  { id: 'usulan', label: 'Usulan definisi' },
  { id: 'uji-silang', label: 'Uji silang' },
  { id: 'relasi', label: 'Relasi' },
  { id: 'kesiapan', label: 'Kesiapan' },
  { id: 'deskripsi', label: 'Deskripsi objek' },
  { id: 'salin', label: 'Salin dari sumber lain' },
];

// Katalog data per sumber: deskripsi tabel/kolom, dataset terkurasi, dan metrik yang
// disahkan admin sistem (RANCANGAN-DATASET-DAN-METRIK fase 3). Pada fase ini katalog
// belum dipakai runtime chat; pemakaiannya oleh AI masuk fase 4.
export default function KatalogDataTab() {
  const [searchParams, setSearchParams] = useSearchParams();
  const [sumber, setSumber] = useState(null);
  const [galat, setGalat] = useState('');
  const [muatUlang, setMuatUlang] = useState(0);
  const sumberId = searchParams.get('sumber') || '';
  const bagianUrl = searchParams.get('bagian');
  const bagian = BAGIAN.some((b) => b.id === bagianUrl) ? bagianUrl : 'dataset';

  useEffect(() => {
    const ctrl = new AbortController();
    api.getKategoriSumber(ctrl.signal)
      .then((data) => { setSumber(Array.isArray(data?.items) ? data.items : []); setGalat(''); })
      .catch((error) => {
        if (!ctrl.signal.aborted) setGalat(pesanGalatApi(error, 'Daftar sumber data gagal dimuat.'));
      });
    return () => ctrl.abort();
  }, [muatUlang]);

  const ganti = (kunci, nilai) => {
    const berikut = new URLSearchParams(searchParams);
    if (nilai) berikut.set(kunci, nilai); else berikut.delete(kunci);
    setSearchParams(berikut, { replace: true });
  };

  const aktif = (sumber || []).find((s) => String(s.id) === sumberId);

  // Seperti KB dan Evaluasi: tanpa sumber di URL, buka sumber pertama.
  useEffect(() => {
    if (sumberId || !sumber?.length) return;
    const berikut = new URLSearchParams(searchParams);
    berikut.set('sumber', String(sumber[0].id));
    setSearchParams(berikut, { replace: true });
  }, [sumber, sumberId, searchParams, setSearchParams]);

  return (
    <div className="space-y-4">
      <AlurAkses
        aktif="objek"
        kunciPanduan="katalog"
        tautan={{ kategori: '/admin/kategori-akses', role: '/admin/role-perusahaan', pengguna: '/admin/pengguna' }}
      >
        <p className="max-w-3xl text-muted">
          <strong className="font-medium text-ink">Katalog Data</strong> memuat tabel dan view dari database sumber. Di halaman ini Anda
          menjelaskan tabel dan kolomnya, menyusun dataset, dan mengesahkan metrik supaya AI memahami datanya.
          Izin akses tidak diatur di sini: tabel dan view dikelompokkan ke <strong className="font-medium text-ink">kategori</strong> di
          Kategori Akses, lalu kategori diberikan ke role di Role Perusahaan.
        </p>
      </AlurAkses>

      <section className={bilahHalaman}>
        <div className="w-full sm:w-auto">
          <PemilihData
            label="Sumber data"
            judul="Pilih sumber data"
            nilai={sumberId}
            cadangan={sumber ? 'Pilih sumber' : 'Memuat…'}
            disabled={!sumber}
            ikon={Database}
            pilihan={(sumber || []).map((s) => ({
              value: String(s.id), label: s.name, hint: s.db_name, keterangan: namaEngine(s.db_engine),
            }))}
            onPilih={(nilai) => ganti('sumber', nilai)}
            cariPlaceholder="Cari nama, engine, atau database"
            kelasTombol={kelasPemilihHalaman}
          />
        </div>
        <p className="basis-full max-w-2xl text-xs leading-relaxed text-muted">
          Definisi di sini disimpan dengan riwayat versi. Chat memakai status kesiapan tiap domain
          (bila kesiapan wajib diaktifkan untuk tenant). SQL belum disusun langsung dari definisi;
          itu menunggu uji terhadap golden set.
        </p>
      </section>

      {aktif && (
        <TabGaris label="Bagian katalog" idDasar="tab-katalog" nilai={bagian}
          onPilih={(v) => ganti('bagian', v === 'dataset' ? '' : v)}
          pilihan={BAGIAN.map((b) => ({ value: b.id, label: b.label }))} />
      )}

      {galat && <ResourceError title="Sumber data gagal dimuat" description={galat} onRetry={() => setMuatUlang((v) => v + 1)} />}
      {sumber && !aktif && !galat && (
        <p className="rounded-lg border border-dashed border-hairline px-4 py-10 text-center text-xs text-muted">
          {sumberId ? 'Sumber tidak ditemukan atau tidak aktif. Pilih sumber lain.' : 'Pilih sumber data untuk mengelola katalognya.'}
        </p>
      )}
      {aktif && bagian === 'dataset' && <DatasetPanel key={aktif.id} sumberId={aktif.id} />}
      {aktif && bagian === 'deskripsi' && <DeskripsiPanel key={aktif.id} sumberId={aktif.id} />}
      {aktif && bagian === 'usulan' && (
        <UsulanPanel key={aktif.id} sumberId={aktif.id}
          onTersimpan={(hasil) => {
            const berikut = new URLSearchParams(searchParams);
            berikut.set('bagian', 'uji-silang');
            berikut.set('dataset', String(hasil.id));
            setSearchParams(berikut, { replace: true });
          }} />
      )}
      {aktif && bagian === 'uji-silang' && (
        <UjiSilangPanel key={aktif.id} sumberId={aktif.id} datasetId={searchParams.get('dataset') || ''}
          onPilihDataset={(v) => ganti('dataset', v)} />
      )}
      {aktif && bagian === 'relasi' && <RelasiPanel key={aktif.id} sumberId={aktif.id} />}
      {aktif && bagian === 'kesiapan' && <KesiapanPanel key={aktif.id} sumberId={aktif.id} />}
      {aktif && bagian === 'salin' && <SalinPanel key={aktif.id} tujuan={aktif} semuaSumber={sumber || []} />}
    </div>
  );
}
