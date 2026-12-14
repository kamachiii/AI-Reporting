import { useEffect, useState } from 'react';
import { BadgeCheck, Ban, Loader2, Plus, Search, Trash2 } from 'lucide-react';

import { api } from '../../../services/api';
import { notify } from '../../../utils/notification';
import { STATUS_RELASI, pesanGalatApi, ringkasBukti, teksPasangan } from '../../../utils/katalogData';
import useKonfirmasi from '../../../hooks/useKonfirmasi';
import ResourceError from '../common/ResourceError';
import { BADGE, INPUT_MONO, LABEL, TOMBOL, TOMBOL_IKON, TOMBOL_UTAMA } from './gaya';
import { KerangkaPanelKatalog } from '../common/KerangkaAdmin';

const NADA = {
  success: 'border-success/30 bg-success/5 text-success',
  warning: 'border-warning/40 bg-warning/5 text-warning',
  error: 'border-error/30 bg-error/5 text-error',
  muted: 'border-hairline bg-surface-soft text-muted',
};

const TEKS_NADA = { success: 'text-success', warning: 'text-warning', error: 'text-error' };
const ANGKA = new Intl.NumberFormat('id-ID');
const fmt = (n) => (n == null ? '–' : ANGKA.format(n));

// Periksa bukti lalu simpan satu pilihan relasi. Simpan hanya setelah bukti layak.
function BuktiRelasi({ sumberId, pilihan, onTersimpan }) {
  const [bukti, setBukti] = useState(null);
  const [sibuk, setSibuk] = useState('');
  const [galat, setGalat] = useState('');
  const ringkas = ringkasBukti(bukti);

  const periksa = async () => {
    setSibuk('bukti'); setGalat('');
    try {
      setBukti(await api.buktiRelasi(sumberId, pilihan));
    } catch (error) {
      setGalat(pesanGalatApi(error, 'Bukti relasi gagal dihitung.'));
    } finally { setSibuk(''); }
  };

  const simpan = async () => {
    setSibuk('simpan'); setGalat('');
    try {
      const hasil = await api.simpanRelasi(sumberId, pilihan);
      notify.success(`Relasi ${hasil.asal} → ${hasil.tujuan} disimpan sebagai usulan.`);
      onTersimpan();
    } catch (error) {
      setGalat(pesanGalatApi(error, 'Relasi gagal disimpan.'));
    } finally { setSibuk(''); }
  };

  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-center gap-2">
        <button type="button" className={TOMBOL} disabled={Boolean(sibuk)} onClick={periksa}>
          {sibuk === 'bukti' ? <Loader2 size={13} className="animate-spin" aria-hidden="true" /> : <Search size={13} aria-hidden="true" />}
          Periksa bukti
        </button>
        {ringkas?.layak && (
          <button type="button" className={TOMBOL_UTAMA} disabled={Boolean(sibuk)} onClick={simpan}>
            {sibuk === 'simpan' ? <Loader2 size={13} className="animate-spin" aria-hidden="true" /> : <Plus size={13} aria-hidden="true" />}
            Simpan relasi
          </button>
        )}
      </div>
      {galat && <p role="alert" className="text-xs text-error">{galat}</p>}
      {bukti && (
        <div className="space-y-1 text-xs" aria-live="polite">
          <p className={TEKS_NADA[ringkas.nada]}>{ringkas.pesan}</p>
          <p className="text-muted">
            Asal: {fmt(bukti.baris_asal)} baris berkunci, {fmt(bukti.kunci_asal)} nilai berbeda · Tujuan: {fmt(bukti.baris_tujuan)} baris,
            {' '}{fmt(bukti.kunci_tujuan)} nilai berbeda · Cocok: {fmt(bukti.cocok)} baris asal
          </p>
        </div>
      )}
    </div>
  );
}

function FormManual({ sumberId, dataset, onTersimpan }) {
  const [asal, setAsal] = useState('');
  const [tujuan, setTujuan] = useState('');
  const [ka, setKa] = useState('');
  const [kt, setKt] = useState('');
  const da = dataset.find((d) => String(d.id) === asal);
  const dt = dataset.find((d) => String(d.id) === tujuan);
  const lengkap = da && dt && ka && kt && asal !== tujuan;
  const pilihan = lengkap ? {
    dataset_asal_id: da.id, dataset_tujuan_id: dt.id, pasangan_kolom: [{ asal: ka, tujuan: kt }], sumber_usulan: 'manual',
  } : null;

  return (
    <div className="space-y-3 rounded-lg border border-hairline bg-surface p-4">
      <h4 className="text-sm font-semibold text-ink">Relasi manual</h4>
      <div className="grid gap-3 md:grid-cols-4">
        <label className={LABEL}>Dataset asal
          <select className={INPUT_MONO} value={asal} onChange={(e) => { setAsal(e.target.value); setKa(''); }}>
            <option value="">Pilih</option>
            {dataset.map((d) => <option key={d.id} value={d.id}>{d.kode}</option>)}
          </select>
        </label>
        <label className={LABEL}>Kolom asal
          <select className={INPUT_MONO} value={ka} onChange={(e) => setKa(e.target.value)} disabled={!da}>
            <option value="">Pilih</option>
            {(da?.kolom || []).map((k) => <option key={k} value={k}>{k}</option>)}
          </select>
        </label>
        <label className={LABEL}>Dataset tujuan
          <select className={INPUT_MONO} value={tujuan} onChange={(e) => { setTujuan(e.target.value); setKt(''); }}>
            <option value="">Pilih</option>
            {dataset.filter((d) => String(d.id) !== asal).map((d) => <option key={d.id} value={d.id}>{d.kode}</option>)}
          </select>
        </label>
        <label className={LABEL}>Kolom kunci tujuan
          <select className={INPUT_MONO} value={kt} onChange={(e) => setKt(e.target.value)} disabled={!dt}>
            <option value="">Pilih</option>
            {(dt?.kolom || []).map((k) => <option key={k} value={k}>{k}</option>)}
          </select>
        </label>
      </div>
      {pilihan
        ? <BuktiRelasi key={JSON.stringify(pilihan)} sumberId={sumberId} pilihan={pilihan} onTersimpan={onTersimpan} />
        : <p className="text-xs text-muted">Pilih dua dataset berbeda dan satu pasangan kolom.</p>}
    </div>
  );
}

// Relasi resmi antar dataset (Fase 2.4). Usulan dari foreign key atau nama kolom kunci; setiap relasi dibuktikan
// dari data sebelum disimpan. Penolakan JOIN di luar relasi resmi saat chat menyusul pada Fase 3.
export default function RelasiPanel({ sumberId }) {
  const [daftar, setDaftar] = useState(null);
  const [usulan, setUsulan] = useState(null);
  const [galat, setGalat] = useState('');
  const [versi, setVersi] = useState(0);
  const [sibuk, setSibuk] = useState(0);
  const { tanya, dialog } = useKonfirmasi();
  const segarkan = () => setVersi((v) => v + 1);

  useEffect(() => {
    const ctrl = new AbortController();
    Promise.all([api.getRelasiDataset(sumberId, ctrl.signal), api.getUsulanRelasi(sumberId, ctrl.signal)])
      .then(([d, u]) => { setDaftar(d.items || []); setUsulan(u); setGalat(''); })
      .catch((error) => { if (!ctrl.signal.aborted) setGalat(pesanGalatApi(error, 'Relasi gagal dimuat.')); });
    return () => ctrl.abort();
  }, [sumberId, versi]);

  const status = async (r, baru) => {
    setSibuk(r.id);
    try {
      await api.ubahStatusRelasi(r.id, baru);
      notify.success(`Relasi ${r.asal} → ${r.tujuan} ${STATUS_RELASI[baru].label.toLowerCase()}.`);
      segarkan();
    } catch (error) {
      notify.error(pesanGalatApi(error, 'Status relasi gagal diubah.'));
    } finally { setSibuk(0); }
  };

  const hapus = async (r) => {
    if (!(await tanya({ judul: 'Hapus relasi', pesan: `Hapus relasi ${r.asal} → ${r.tujuan}?`, teksYa: 'Hapus' }))) return;
    setSibuk(r.id);
    try {
      await api.hapusRelasi(r.id);
      segarkan();
    } catch (error) {
      notify.error(pesanGalatApi(error, 'Relasi gagal dihapus.'));
    } finally { setSibuk(0); }
  };

  if (galat) return <ResourceError title="Relasi gagal dimuat" description={galat} onRetry={segarkan} />;
  if (!daftar || !usulan) return <KerangkaPanelKatalog label="Memuat relasi…" />;

  return (
    <section className="space-y-4">
      <div className="rounded-lg border border-hairline bg-surface p-4">
        <h3 className="text-sm font-semibold text-ink">Relasi antar dataset</h3>
        <p className="mt-1 max-w-2xl text-xs leading-relaxed text-muted">
          Kunci gabung yang sah antar dataset, misalnya penjualan ke cabang. Setiap relasi dibuktikan dari data:
          kunci tujuan harus unik, dan sebagian besar kunci asal harus ditemukan di tujuan. Relasi yang disahkan belum
          membatasi chat; pembatasan JOIN menyusul pada fase berikutnya.
        </p>
      </div>

      <div className="space-y-2 rounded-lg border border-hairline bg-surface p-4">
        <h4 className="text-sm font-semibold text-ink">Relasi tersimpan</h4>
        {daftar.length === 0 ? <p className="text-xs text-muted">Belum ada relasi.</p> : (
          <div className="relative overflow-x-auto rounded-md border border-hairline">
            <table className="w-full text-left text-xs">
              <thead className="bg-surface-soft text-[11px] text-muted">
                <tr>
                  <th scope="col" className="px-3 py-2 font-medium">Relasi</th>
                  <th scope="col" className="px-3 py-2 font-medium">Kunci</th>
                  <th scope="col" className="px-3 py-2 font-medium">Kardinalitas</th>
                  <th scope="col" className="px-3 py-2 text-right font-medium">Cocok</th>
                  <th scope="col" className="px-3 py-2 font-medium">Status</th>
                  <th scope="col" className="px-3 py-2"><span className="sr-only">Aksi</span></th>
                </tr>
              </thead>
              <tbody>
                {daftar.map((r) => {
                  const st = STATUS_RELASI[r.status] || STATUS_RELASI.usulan;
                  return (
                    <tr key={r.id} className="border-t border-hairline align-top">
                      <td className="px-3 py-2 font-mono text-[11px] text-ink">{r.asal} → {r.tujuan}</td>
                      <td className="px-3 py-2 font-mono text-[11px] text-muted">{teksPasangan(r.pasangan_kolom)}</td>
                      <td className="px-3 py-2 text-muted">{r.kardinalitas}</td>
                      <td className="px-3 py-2 text-right tabular-nums text-muted">{r.bukti?.persen_cocok != null ? `${r.bukti.persen_cocok}%` : '–'}</td>
                      <td className="px-3 py-2">
                        <span className={`${BADGE} whitespace-nowrap ${NADA[st.nada]}`}>{st.label}</span>
                        {r.galat && <p className="mt-1 max-w-64 text-[11px] text-error">{r.galat}</p>}
                      </td>
                      <td className="whitespace-nowrap px-3 py-2 text-right">
                        {r.status !== 'disahkan' && (
                          <button type="button" className={TOMBOL_IKON} aria-label={`Sahkan relasi ${r.asal} ke ${r.tujuan}`}
                            title="Sahkan" disabled={sibuk === r.id || Boolean(r.galat)} onClick={() => status(r, 'disahkan')}>
                            <BadgeCheck size={14} aria-hidden="true" />
                          </button>
                        )}
                        {r.status !== 'ditolak' && (
                          <button type="button" className={TOMBOL_IKON} aria-label={`Tolak relasi ${r.asal} ke ${r.tujuan}`}
                            title="Tolak" disabled={sibuk === r.id} onClick={() => status(r, 'ditolak')}>
                            <Ban size={14} aria-hidden="true" />
                          </button>
                        )}
                        <button type="button" className={TOMBOL_IKON} aria-label={`Hapus relasi ${r.asal} ke ${r.tujuan}`}
                          title="Hapus" disabled={sibuk === r.id} onClick={() => hapus(r)}>
                          <Trash2 size={14} aria-hidden="true" />
                        </button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <div className="space-y-3 rounded-lg border border-hairline bg-surface p-4">
        <h4 className="text-sm font-semibold text-ink">Usulan</h4>
        {usulan.items.length === 0 && (
          <p className="text-xs text-muted">
            {usulan.dataset.length < 2 ? 'Butuh minimal dua dataset valid untuk mengusulkan relasi.' : 'Tidak ada usulan baru dari nama kolom atau foreign key.'}
          </p>
        )}
        {usulan.items.map((u) => (
          <div key={`${u.dataset_asal_id}-${u.dataset_tujuan_id}-${teksPasangan(u.pasangan_kolom)}`}
            className="space-y-2 rounded-md border border-hairline px-3 py-2">
            <div className="flex flex-wrap items-center gap-2 text-xs">
              <span className="font-mono text-ink">{u.asal} → {u.tujuan}</span>
              <span className="font-mono text-muted">{teksPasangan(u.pasangan_kolom)}</span>
              <span className={`${BADGE} ${NADA.muted}`}>{u.sumber_usulan === 'foreign_key' ? 'Foreign key' : 'Nama kolom'}</span>
            </div>
            <p className="text-[11px] text-muted">{u.alasan}</p>
            <BuktiRelasi sumberId={sumberId} pilihan={u} onTersimpan={segarkan} />
          </div>
        ))}
      </div>

      {usulan.dataset.length >= 2 && <FormManual sumberId={sumberId} dataset={usulan.dataset} onTersimpan={segarkan} />}
      {dialog}
    </section>
  );
}
