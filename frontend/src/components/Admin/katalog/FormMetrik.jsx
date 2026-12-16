import { useEffect, useState } from 'react';
import { Loader2 } from 'lucide-react';

import {
  SATUAN_METRIK, formDariMetrik, formMetrikKosong, payloadMetrik, pesanGalatApi,
} from '../../../utils/katalogData';
import ModalFrame from '../common/ModalFrame';
import { Input, Label, Select, Textarea } from '../../ui/Kolom';
import Tombol from '../../ui/Tombol';
import { LABEL, kelasFooterForm } from '../../ui/gaya';
import TombolTutupModal from '../common/TombolTutupModal';
import useFormMetrik from './useFormMetrik';

function IsiFormMetrik({ dataset, awal, onTutup, onTersimpan, onSibuk }) {
  const ubah = Boolean(awal);
  const { simpan: simpanMetrik } = useFormMetrik(dataset, awal);
  const [form, setForm] = useState(() => (awal ? formDariMetrik(awal) : formMetrikKosong()));
  const [galat, setGalat] = useState([]);
  const [sibuk, setSibuk] = useState(false);
  const set = (kunci, nilai) => setForm((f) => ({ ...f, [kunci]: nilai }));

  // Bingkai modal ada di luar isi ini: kabari dia agar Escape ikut terkunci selama simpan berjalan.
  useEffect(() => {
    onSibuk(sibuk);
    return () => onSibuk(false);
  }, [sibuk, onSibuk]);

  const simpan = async (event) => {
    event.preventDefault();
    const { payload, galat: g } = payloadMetrik(form, { ubah });
    if (g.length) { setGalat(g); return; }
    setSibuk(true);
    setGalat([]);
    try {
      const hasil = await simpanMetrik(payload);
      onTersimpan(hasil);
    } catch (error) {
      setGalat([pesanGalatApi(error, 'Metrik gagal disimpan.')]);
      setSibuk(false);
    }
  };

  return (
    <form onSubmit={simpan} className="relative w-full space-y-4 rounded-lg bg-surface p-5 shadow-lg">
      <TombolTutupModal onClick={onTutup} disabled={sibuk} />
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
        <Label>Kode
          <Input value={form.kode} disabled={ubah} autoFocus={!ubah} onChange={(e) => set('kode', e.target.value)}
            placeholder="omzet_unit" mono />
        </Label>
        <Label>Nama
          <Input value={form.nama} onChange={(e) => set('nama', e.target.value)} placeholder="Omzet unit" />
        </Label>
      </div>
      <Label>Ekspresi agregat
        <Textarea value={form.ekspresi} onChange={(e) => set('ekspresi', e.target.value)} rows={2}
          spellCheck={false} placeholder="SUM(hjakhir)" mono />
        <span className="mt-1 block font-normal">
          Satu ekspresi dengan agregat (SUM, COUNT, AVG, MIN, MAX) atas kolom dataset tanpa awalan alias.
        </span>
      </Label>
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
        <Label>Satuan
          <Select value={form.satuan} onChange={(e) => set('satuan', e.target.value)}>
            <option value="">Pilih satuan</option>
            {SATUAN_METRIK.map((s) => <option key={s} value={s}>{s}</option>)}
          </Select>
        </Label>
      </div>
      <Label>Sinonim (pisahkan dengan koma)
        <Input value={form.sinonim} onChange={(e) => set('sinonim', e.target.value)}
          placeholder="omzet, penjualan rupiah" />
      </Label>
      <Label>Deskripsi (opsional)
        <Textarea value={form.deskripsi} onChange={(e) => set('deskripsi', e.target.value)} rows={2} />
      </Label>

      {galat.length > 0 && (
        <ul role="alert" className="space-y-1 rounded-md border border-error/20 bg-error/5 px-3 py-2 text-xs text-error">
          {galat.map((g) => <li key={g}>{g}</li>)}
        </ul>
      )}

      <div className={kelasFooterForm}>
        <Tombol type="button" onClick={onTutup} disabled={sibuk} variasi="sekunder" ukuran="kecil">Batal</Tombol>
        <Tombol type="submit" disabled={sibuk} variasi="utama" ukuran="kecil">
          {sibuk && <Loader2 size={13} className="animate-spin" aria-hidden="true" />}
          {ubah ? 'Simpan perubahan' : 'Buat metrik'}
        </Tombol>
      </div>
    </form>
  );
}

export default function FormMetrik({ open, dataset, awal, onTutup, onTersimpan }) {
  const [sibuk, setSibuk] = useState(false);
  return (
    <ModalFrame open={open} onClose={onTutup} labelId="judul-form-metrik" tutupDiLatar={false} sibuk={sibuk}
      panelClassName="max-w-xl max-h-[calc(100vh-2rem)] overflow-y-auto">
      {open && dataset && <IsiFormMetrik key={awal?.id ?? 'baru'} dataset={dataset} awal={awal}
        onTutup={onTutup} onTersimpan={onTersimpan} onSibuk={setSibuk} />}
    </ModalFrame>
  );
}
