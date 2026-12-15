import { useState } from 'react';
import { Loader2 } from 'lucide-react';

import { api } from '../../../services/api';
import {
  SATUAN_METRIK, formDariMetrik, formMetrikKosong, payloadMetrik, pesanGalatApi,
} from '../../../utils/katalogData';
import ModalFrame from '../common/ModalFrame';
import { INPUT, INPUT_MONO, LABEL, TOMBOL, TOMBOL_UTAMA } from './gaya';
import { kelasFooterForm } from '../../../utils/adminUi';
import TombolTutupModal from '../common/TombolTutupModal';

function IsiFormMetrik({ dataset, awal, onTutup, onTersimpan }) {
  const ubah = Boolean(awal);
  const [form, setForm] = useState(() => (awal ? formDariMetrik(awal) : formMetrikKosong()));
  const [galat, setGalat] = useState([]);
  const [sibuk, setSibuk] = useState(false);
  const set = (kunci, nilai) => setForm((f) => ({ ...f, [kunci]: nilai }));

  const simpan = async (event) => {
    event.preventDefault();
    const { payload, galat: g } = payloadMetrik(form, { ubah });
    if (g.length) { setGalat(g); return; }
    setSibuk(true);
    setGalat([]);
    try {
      const hasil = ubah
        ? await api.ubahKatalogMetrik(awal.id, payload)
        : await api.buatKatalogMetrik(dataset.id, payload);
      onTersimpan(hasil);
    } catch (error) {
      setGalat([pesanGalatApi(error, 'Metrik gagal disimpan.')]);
      setSibuk(false);
    }
  };

  return (
    <form onSubmit={simpan} className="relative w-full space-y-4 rounded-lg bg-surface p-5 shadow-lg">
      <TombolTutupModal onClick={onTutup} />
      <div className="pr-8">
        <h3 id="judul-form-metrik" className="text-sm font-semibold text-ink">
          {ubah ? `Ubah metrik · ${awal.kode}` : `Metrik baru · ${dataset.kode}`}
        </h3>
        <p className="mt-1 text-xs leading-relaxed text-muted">
          Metrik dihitung dari baris dataset setelah filter wajib. Metrik baru berstatus draf
          dan belum dipakai sebagai definisi resmi sampai disahkan.
        </p>
      </div>

      {ubah && awal.status === 'disahkan' && (
        <p className="rounded-md border border-warning/40 bg-warning/5 px-3 py-2 text-xs text-ink">
          Mengubah ekspresi, sifat aditif, atau satuan mengembalikan metrik ini ke draf.
        </p>
      )}

      <div className="grid gap-3 sm:grid-cols-2">
        <label className={LABEL}>Kode
          <input value={form.kode} disabled={ubah} autoFocus={!ubah} onChange={(e) => set('kode', e.target.value)}
            placeholder="omzet_unit" className={INPUT_MONO} />
        </label>
        <label className={LABEL}>Nama
          <input value={form.nama} onChange={(e) => set('nama', e.target.value)} placeholder="Omzet unit"
            className={INPUT} />
        </label>
      </div>
      <label className={LABEL}>Ekspresi agregat
        <textarea value={form.ekspresi} onChange={(e) => set('ekspresi', e.target.value)} rows={2}
          spellCheck={false} placeholder="SUM(hjakhir)" className={INPUT_MONO} />
        <span className="mt-1 block font-normal">
          Satu ekspresi dengan agregat (SUM, COUNT, AVG, MIN, MAX) atas kolom dataset tanpa awalan alias.
        </span>
      </label>
      {(dataset.kolom || []).length > 0 && (
        <details className="text-xs text-muted">
          <summary className="cursor-pointer">Kolom dataset ({dataset.kolom.length})</summary>
          <p className="mt-1 break-words font-mono text-[11px] leading-relaxed">
            {dataset.kolom.map((k) => k.nama).join(', ')}
          </p>
        </details>
      )}

      <div className="grid gap-3 sm:grid-cols-2">
        <fieldset>
          <legend className={LABEL}>Boleh dijumlahkan lintas kelompok?</legend>
          <div className="mt-1 flex gap-4 text-sm text-ink">
            {[['ya', 'Ya (aditif)'], ['tidak', 'Tidak']].map(([nilai, label]) => (
              <label key={nilai} className="inline-flex items-center gap-1.5">
                <input type="radio" name="aditif" value={nilai} checked={form.aditif === nilai}
                  onChange={() => set('aditif', nilai)} />
                {label}
              </label>
            ))}
          </div>
          <span className="mt-1 block text-[11px] text-muted">AVG, rasio, dan COUNT DISTINCT tidak aditif.</span>
        </fieldset>
        <label className={LABEL}>Satuan
          <select value={form.satuan} onChange={(e) => set('satuan', e.target.value)} className={INPUT}>
            <option value="">Pilih satuan</option>
            {SATUAN_METRIK.map((s) => <option key={s} value={s}>{s}</option>)}
          </select>
        </label>
      </div>
      <label className={LABEL}>Sinonim (pisahkan dengan koma)
        <input value={form.sinonim} onChange={(e) => set('sinonim', e.target.value)}
          placeholder="omzet, penjualan rupiah" className={INPUT} />
      </label>
      <label className={LABEL}>Deskripsi (opsional)
        <textarea value={form.deskripsi} onChange={(e) => set('deskripsi', e.target.value)} rows={2}
          className={INPUT} />
      </label>

      {galat.length > 0 && (
        <ul role="alert" className="space-y-1 rounded-md border border-error/20 bg-error/5 px-3 py-2 text-xs text-error">
          {galat.map((g) => <li key={g}>{g}</li>)}
        </ul>
      )}

      <div className={kelasFooterForm}>
        <button type="button" onClick={onTutup} disabled={sibuk} className={TOMBOL}>Batal</button>
        <button type="submit" disabled={sibuk} className={TOMBOL_UTAMA}>
          {sibuk && <Loader2 size={13} className="animate-spin" aria-hidden="true" />}
          {ubah ? 'Simpan perubahan' : 'Buat metrik'}
        </button>
      </div>
    </form>
  );
}

export default function FormMetrik({ open, dataset, awal, onTutup, onTersimpan }) {
  return (
    <ModalFrame open={open} onClose={onTutup} labelId="judul-form-metrik" tutupDiLatar={false}
      panelClassName="max-w-xl max-h-[calc(100vh-2rem)] overflow-y-auto">
      {open && dataset && <IsiFormMetrik key={awal?.id ?? 'baru'} dataset={dataset} awal={awal}
        onTutup={onTutup} onTersimpan={onTersimpan} />}
    </ModalFrame>
  );
}
