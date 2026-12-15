import { useState } from 'react';
import { Copy, Database, Loader2 } from 'lucide-react';

import { notify } from '../../../utils/notification';
import { STATUS_SALIN, namaButirSalin, pesanGalatApi, ringkasSalin } from '../../../utils/katalogData';
import PemilihData from '../common/PemilihData';
import { BADGE, TOMBOL, TOMBOL_UTAMA } from './gaya';
import { kotakGulir } from '../../../utils/adminUi';
import useSalinKatalog from './useSalinKatalog';

const NADA = {
  success: 'border-success/30 bg-success/5 text-success',
  muted: 'border-hairline bg-surface-soft text-muted',
  error: 'border-error/30 bg-error/5 text-error',
};

const JENIS = { deskripsi: 'Deskripsi', dataset: 'Dataset', metrik: 'Metrik' };

// Templat katalog lintas sumber (review 4.7): definisi sumber lain divalidasi ulang terhadap skema
// sumber ini. Pratinjau dulu; salinan hanya disimpan bila semua butir valid. Yang sudah ada tidak ditimpa.
export default function SalinPanel({ tujuan, semuaSumber, onSelesai }) {
  const [asalId, setAsalId] = useState('');
  const [laporan, setLaporan] = useState(null);
  const [galat, setGalat] = useState('');
  const [sibuk, setSibuk] = useState('');
  const [konfirmasi, setKonfirmasi] = useState(false);
  const { salin } = useSalinKatalog(tujuan.id);

  const kandidat = semuaSumber.filter((s) => s.id !== tujuan.id && s.db_engine === tujuan.db_engine);

  const pilihAsal = (nilai) => {
    setAsalId(nilai);
    setLaporan(null);
    setGalat('');
    setKonfirmasi(false);
  };

  const jalankan = async (terapkan) => {
    setSibuk(terapkan ? 'terapkan' : 'pratinjau');
    setGalat('');
    try {
      const hasil = await salin(asalId, terapkan);
      setLaporan(hasil);
      if (terapkan) {
        notify.success(`${hasil.ringkasan.siap} definisi disalin ke ${tujuan.name}.`);
        onSelesai?.();
      }
    } catch (error) {
      setGalat(pesanGalatApi(error, terapkan ? 'Salinan gagal disimpan.' : 'Pratinjau gagal dimuat.'));
    } finally {
      setSibuk('');
      setKonfirmasi(false);
    }
  };

  const ringkas = laporan && !laporan.diterapkan ? ringkasSalin(laporan) : null;

  return (
    <section className="space-y-4 rounded-lg border border-hairline bg-surface p-4">
      <div>
        <h3 className="text-sm font-semibold text-ink">Salin katalog dari sumber lain</h3>
        <p className="mt-1 max-w-2xl text-xs leading-relaxed text-muted">
          Untuk sumber dengan skema yang sama. Setiap deskripsi, dataset, dan metrik diperiksa ulang terhadap
          skema {tujuan.name}. Definisi yang sudah ada tidak ditimpa, dan metrik masuk sebagai draf karena
          pengesahan berlaku per sumber.
        </p>
      </div>

      <div className="flex flex-wrap items-end gap-3">
        <div className="text-[11px] font-medium text-muted">
          <span className="mb-1 block">Salin dari</span>
          <PemilihData
            label="Sumber asal"
            judul="Pilih sumber asal"
            nilai={asalId}
            cadangan={kandidat.length ? 'Pilih sumber asal' : 'Tidak ada sumber sejenis'}
            disabled={!kandidat.length || Boolean(sibuk)}
            ikon={Database}
            pilihan={kandidat.map((s) => ({ value: String(s.id), label: s.name, hint: s.db_engine, keterangan: s.db_name }))}
            onPilih={pilihAsal}
            cariPlaceholder="Cari nama atau database"
            kelasTombol="min-h-10 w-72 max-w-full"
          />
        </div>
        <button type="button" className={TOMBOL} disabled={!asalId || Boolean(sibuk)} onClick={() => jalankan(false)}>
          {sibuk === 'pratinjau' ? <Loader2 size={13} className="animate-spin" aria-hidden="true" /> : null}
          Periksa
        </button>
      </div>

      {galat && <p role="alert" className="text-xs text-error">{galat}</p>}

      {laporan && (
        <div className="space-y-3">
          <p className="text-xs text-ink" aria-live="polite">
            {laporan.diterapkan
              ? `Selesai: ${laporan.ringkasan.siap} disalin, ${laporan.ringkasan.sudah_ada} sudah ada dan dilewati.`
              : ringkas.pesan}
          </p>
          {ringkas?.bolehTerapkan && (
            konfirmasi ? (
              <div className="flex flex-wrap items-center gap-2">
                <span className="text-xs text-ink">Simpan {laporan.ringkasan.siap} definisi ke {tujuan.name}?</span>
                <button type="button" className={TOMBOL_UTAMA} disabled={Boolean(sibuk)} onClick={() => jalankan(true)}>
                  {sibuk === 'terapkan' ? <Loader2 size={13} className="animate-spin" aria-hidden="true" /> : <Copy size={13} aria-hidden="true" />}
                  Ya, salin
                </button>
                <button type="button" className={TOMBOL} disabled={Boolean(sibuk)} onClick={() => setKonfirmasi(false)}>Batal</button>
              </div>
            ) : (
              <button type="button" className={TOMBOL_UTAMA} onClick={() => setKonfirmasi(true)}>
                <Copy size={13} aria-hidden="true" /> Salin {laporan.ringkasan.siap} definisi
              </button>
            )
          )}
          <div className={kotakGulir}>
            <table className="w-full text-left text-xs">
              <thead className="bg-surface-soft text-[11px] text-muted">
                <tr>
                  <th scope="col" className="px-3 py-2 font-medium">Jenis</th>
                  <th scope="col" className="px-3 py-2 font-medium">Definisi</th>
                  <th scope="col" className="px-3 py-2 font-medium">Status</th>
                  <th scope="col" className="px-3 py-2 font-medium">Keterangan</th>
                </tr>
              </thead>
              <tbody>
                {laporan.butir.map((b, i) => {
                  const st = STATUS_SALIN[b.status] || STATUS_SALIN.tidak_valid;
                  return (
                    <tr key={`${b.jenis}-${namaButirSalin(b)}-${i}`} className="border-t border-hairline align-top">
                      <td className="px-3 py-2 text-muted">{JENIS[b.jenis] || b.jenis}</td>
                      <td className="px-3 py-2 font-mono text-[11px] text-ink">{namaButirSalin(b)}</td>
                      <td className="px-3 py-2"><span className={`${BADGE} whitespace-nowrap ${NADA[st.nada]}`}>{st.label}</span></td>
                      <td className="px-3 py-2 text-muted">
                        {b.galat || (b.jenis === 'metrik' && b.status_sumber === 'disahkan' && b.status === 'siap'
                          ? 'Disahkan di sumber asal; masuk sebagai draf' : '')}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </section>
  );
}
