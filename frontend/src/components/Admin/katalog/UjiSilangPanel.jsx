import { useEffect, useState } from 'react';
import { Loader2, Table2, Trash2 } from 'lucide-react';

import { api } from '../../../services/api';
import { notify } from '../../../utils/notification';
import { STATUS_UJI_SILANG, payloadUjiSilang, pesanGalatApi } from '../../../utils/katalogData';
import useKonfirmasi from '../../../hooks/useKonfirmasi';
import PemilihData from '../common/PemilihData';
import ResourceError from '../common/ResourceError';
import { BADGE, INPUT, LABEL, TOMBOL_IKON, TOMBOL_UTAMA } from './gaya';

const NADA = {
  success: 'border-success/30 bg-success/5 text-success',
  warning: 'border-warning/40 bg-warning/5 text-warning',
  error: 'border-error/30 bg-error/5 text-error',
  muted: 'border-hairline bg-surface-soft text-muted',
};

const ANGKA = new Intl.NumberFormat('id-ID');
const fmt = (n) => (n == null ? '–' : ANGKA.format(n));
const fmtSelisih = (n) => (n == null ? '–' : `${n > 0 ? '+' : ''}${ANGKA.format(n)}`);

const FORM_KOSONG = { tahun: String(new Date().getFullYear() - 1), jumlah: '', nominal: '', sumber: '', penjelasan: '' };

// Uji silang dataset dengan angka laporan resmi dealer (Fase 2.3). Angka dataset dihitung ulang setiap kali
// disimpan; baris "Selisih" tanpa penjelasan menahan status Siap domain.
export default function UjiSilangPanel({ sumberId, datasetId, onPilihDataset }) {
  const [daftar, setDaftar] = useState(null);
  const [data, setData] = useState(null);
  const [galat, setGalat] = useState('');
  const [form, setForm] = useState(FORM_KOSONG);
  const [galatForm, setGalatForm] = useState([]);
  const [sibuk, setSibuk] = useState(false);
  const [versi, setVersi] = useState(0);
  const { tanya, dialog } = useKonfirmasi();

  useEffect(() => {
    const ctrl = new AbortController();
    api.getKatalogDataset(sumberId, ctrl.signal)
      .then((d) => setDaftar(d.items || []))
      .catch((error) => { if (!ctrl.signal.aborted) setGalat(pesanGalatApi(error, 'Daftar dataset gagal dimuat.')); });
    return () => ctrl.abort();
  }, [sumberId]);

  useEffect(() => {
    if (!datasetId) return undefined;
    const ctrl = new AbortController();
    api.getUjiSilang(datasetId, ctrl.signal)
      .then((d) => { setData(d); setGalat(''); })
      .catch((error) => { if (!ctrl.signal.aborted) setGalat(pesanGalatApi(error, 'Uji silang gagal dimuat.')); });
    return () => ctrl.abort();
  }, [datasetId, versi]);

  const ubah = (kunci) => (e) => setForm((f) => ({ ...f, [kunci]: e.target.value }));

  const simpan = async (e) => {
    e.preventDefault();
    const { payload, galat: g } = payloadUjiSilang(form);
    setGalatForm(g);
    if (!payload) return;
    setSibuk(true);
    try {
      setData(await api.simpanUjiSilang(datasetId, payload));
      notify.success(`Uji silang ${payload.tahun} disimpan.`);
      setForm((f) => ({ ...FORM_KOSONG, sumber: f.sumber }));
    } catch (error) {
      setGalatForm([pesanGalatApi(error, 'Uji silang gagal disimpan.')]);
    } finally { setSibuk(false); }
  };

  const hapus = async (tahun) => {
    if (!(await tanya({ judul: 'Hapus uji silang', pesan: `Hapus angka pembanding tahun ${tahun}?`, teksYa: 'Hapus' }))) return;
    try {
      await api.hapusUjiSilang(datasetId, tahun);
      setVersi((v) => v + 1);
    } catch (error) {
      notify.error(pesanGalatApi(error, 'Uji silang gagal dihapus.'));
    }
  };

  const ubahBaris = (b) => setForm({
    tahun: String(b.tahun), jumlah: b.jumlah_pembanding == null ? '' : String(b.jumlah_pembanding),
    nominal: b.nominal_pembanding == null ? '' : String(b.nominal_pembanding),
    sumber: b.sumber_pembanding || '', penjelasan: b.penjelasan || '',
  });

  return (
    <section className="space-y-4 rounded-lg border border-hairline bg-surface p-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h3 className="text-sm font-semibold text-ink">Uji silang dengan laporan resmi</h3>
          <p className="mt-1 max-w-2xl text-xs leading-relaxed text-muted">
            Masukkan total tahunan dari laporan resmi dealer. Sistem menghitung angka dataset untuk tahun yang sama
            dan menampilkan selisihnya. Selisih yang wajar (misalnya beda dasar tanggal) cukup dijelaskan.
          </p>
        </div>
        <div className="text-[11px] font-medium text-muted">
          <span className="mb-1 block">Dataset</span>
          <PemilihData
            label="Dataset"
            judul="Pilih dataset"
            nilai={datasetId ? String(datasetId) : ''}
            cadangan={daftar ? (daftar.length ? 'Pilih dataset' : 'Belum ada dataset') : 'Memuat…'}
            disabled={!daftar?.length}
            ikon={Table2}
            pilihan={(daftar || []).map((d) => ({ value: String(d.id), label: d.kode, keterangan: d.nama }))}
            onPilih={(v) => { setData(null); onPilihDataset(v); }}
            cariPlaceholder="Cari kode atau nama"
            kelasTombol="min-h-10 w-64 max-w-full"
          />
        </div>
      </div>

      {galat && <ResourceError title="Uji silang gagal dimuat" description={galat} onRetry={() => setVersi((v) => v + 1)} />}
      {!datasetId && !galat && <p className="py-6 text-center text-xs text-muted">Pilih dataset untuk diuji silang.</p>}

      {datasetId && data && (
        <>
          {!data.metrik_nominal && (
            <p className="text-xs text-muted">Dataset ini belum punya metrik rupiah aditif; hanya jumlah baris yang dibandingkan.</p>
          )}
          <form onSubmit={simpan} className="grid gap-3 md:grid-cols-[6rem_minmax(0,1fr)_minmax(0,1fr)_minmax(0,1.4fr)]">
            <label className={LABEL}>Tahun
              <input className={INPUT} inputMode="numeric" value={form.tahun} onChange={ubah('tahun')} />
            </label>
            <label className={LABEL}>Jumlah di laporan
              <input className={INPUT} inputMode="numeric" value={form.jumlah} onChange={ubah('jumlah')} placeholder="2.695" />
            </label>
            <label className={LABEL}>Nominal di laporan (Rp)
              <input className={INPUT} inputMode="decimal" value={form.nominal} onChange={ubah('nominal')}
                disabled={!data.metrik_nominal} placeholder={data.metrik_nominal ? '141.858.487.432' : 'tidak ada metrik rupiah'} />
            </label>
            <label className={LABEL}>Sumber angka
              <input className={INPUT} value={form.sumber} onChange={ubah('sumber')} placeholder="Laporan penjualan tahunan DMS" />
            </label>
            <label className={`${LABEL} md:col-span-3`}>Penjelasan selisih (opsional)
              <input className={INPUT} value={form.penjelasan} onChange={ubah('penjelasan')} />
            </label>
            <div className="flex items-end">
              <button type="submit" className={TOMBOL_UTAMA} disabled={sibuk}>
                {sibuk && <Loader2 size={13} className="animate-spin" aria-hidden="true" />}
                Hitung dan simpan
              </button>
            </div>
          </form>
          {galatForm.length > 0 && <p role="alert" className="text-xs text-error">{galatForm.join(' ')}</p>}

          {data.items.length === 0 ? <p className="text-xs text-muted">Belum ada angka pembanding.</p> : (
            <div className="relative overflow-x-auto rounded-md border border-hairline">
              <table className="w-full text-right text-xs">
                <thead className="bg-surface-soft text-[11px] text-muted">
                  <tr>
                    <th scope="col" className="px-3 py-2 text-left font-medium">Tahun</th>
                    <th scope="col" className="px-3 py-2 font-medium">Jumlah dataset</th>
                    <th scope="col" className="px-3 py-2 font-medium">Jumlah laporan</th>
                    <th scope="col" className="px-3 py-2 font-medium">Selisih</th>
                    <th scope="col" className="px-3 py-2 font-medium">Nominal dataset</th>
                    <th scope="col" className="px-3 py-2 font-medium">Nominal laporan</th>
                    <th scope="col" className="px-3 py-2 font-medium">Selisih</th>
                    <th scope="col" className="px-3 py-2 text-left font-medium">Status</th>
                    <th scope="col" className="px-3 py-2"><span className="sr-only">Aksi</span></th>
                  </tr>
                </thead>
                <tbody className="tabular-nums">
                  {data.items.map((b) => {
                    const st = STATUS_UJI_SILANG[b.status] || STATUS_UJI_SILANG.belum_diisi;
                    return (
                      <tr key={b.tahun} className="border-t border-hairline align-top">
                        <td className="px-3 py-2 text-left">
                          <button type="button" className="text-ink underline-offset-2 hover:underline" onClick={() => ubahBaris(b)}>{b.tahun}</button>
                        </td>
                        <td className="px-3 py-2 text-ink">{fmt(b.jumlah_dataset)}</td>
                        <td className="px-3 py-2 text-muted">{fmt(b.jumlah_pembanding)}</td>
                        <td className="px-3 py-2 text-muted">{fmtSelisih(b.selisih_jumlah)}</td>
                        <td className="px-3 py-2 text-ink">{fmt(b.nominal_dataset)}</td>
                        <td className="px-3 py-2 text-muted">{fmt(b.nominal_pembanding)}</td>
                        <td className="px-3 py-2 text-muted">{fmtSelisih(b.selisih_nominal)}</td>
                        <td className="px-3 py-2 text-left">
                          <span className={`${BADGE} whitespace-nowrap ${NADA[st.nada]}`}>{st.label}</span>
                          <p className="mt-1 max-w-56 text-[11px] text-muted">{b.sumber_pembanding}{b.penjelasan ? ` · ${b.penjelasan}` : ''}</p>
                        </td>
                        <td className="px-3 py-2">
                          <button type="button" className={TOMBOL_IKON} aria-label={`Hapus uji silang ${b.tahun}`} onClick={() => hapus(b.tahun)}>
                            <Trash2 size={13} aria-hidden="true" />
                          </button>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </>
      )}
      {dialog}
    </section>
  );
}
