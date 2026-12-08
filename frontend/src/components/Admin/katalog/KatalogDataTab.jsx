import { useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { Database } from 'lucide-react';

import { api } from '../../../services/api';
import { pesanGalatApi } from '../../../utils/katalogData';
import PemilihData from '../common/PemilihData';
import ResourceError from '../common/ResourceError';
import DatasetPanel from './DatasetPanel';
import DeskripsiPanel from './DeskripsiPanel';
import KesiapanPanel from './KesiapanPanel';
import RelasiPanel from './RelasiPanel';
import SalinPanel from './SalinPanel';
import UjiSilangPanel from './UjiSilangPanel';
import UsulanPanel from './UsulanPanel';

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

  return (
    <div className="space-y-4">
      <section className="flex flex-wrap items-end gap-4 rounded-lg border border-hairline bg-surface px-4 py-3">
        <div className="text-[11px] font-medium text-muted">
          <span className="mb-1 block">Sumber data</span>
          <PemilihData
            label="Sumber data"
            judul="Pilih sumber data"
            nilai={sumberId}
            cadangan={sumber ? 'Pilih sumber' : 'Memuat…'}
            disabled={!sumber}
            ikon={Database}
            pilihan={(sumber || []).map((s) => ({
              value: String(s.id), label: s.name, hint: s.db_engine, keterangan: s.db_name,
            }))}
            onPilih={(nilai) => ganti('sumber', nilai)}
            cariPlaceholder="Cari nama, engine, atau database"
            kelasTombol="min-h-10 w-72 max-w-full"
          />
        </div>
        {aktif && (
          <div role="tablist" aria-label="Bagian katalog" className="flex rounded-md border border-hairline p-0.5">
            {BAGIAN.map((b) => (
              <button key={b.id} type="button" role="tab" aria-selected={bagian === b.id}
                onClick={() => ganti('bagian', b.id === 'dataset' ? '' : b.id)}
                className={`rounded px-3 py-1.5 text-xs font-medium focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary/40 ${bagian === b.id ? 'bg-primary text-on-primary' : 'text-muted hover:text-ink'}`}>
                {b.label}
              </button>
            ))}
          </div>
        )}
        <p className="basis-full text-xs leading-relaxed text-muted lg:ml-auto lg:basis-auto lg:max-w-md">
          Definisi di sini disimpan dan diberi versi. Chat baru memakai status kesiapan per domain
          (bila kesiapan wajib aktif untuk tenant); penyusunan SQL dari definisi menyusul setelah diuji
          terhadap golden set.
        </p>
      </section>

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
