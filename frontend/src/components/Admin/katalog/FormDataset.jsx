import { useId, useState } from 'react';
import { Loader2, Plus, ScanSearch, Trash2 } from 'lucide-react';

import { api } from '../../../services/api';
import {
  DOMAIN_KESIAPAN, OPERATOR_FILTER, formDariDataset, formDatasetKosong, infoOperator, payloadDataset, pesanGalatApi,
} from '../../../utils/katalogData';
import ModalFrame from '../common/ModalFrame';
import { INPUT, INPUT_DASAR, INPUT_MONO, INPUT_MONO_DASAR, LABEL, TOMBOL, TOMBOL_IKON, TOMBOL_UTAMA } from './gaya';
import { kelasFooterForm } from '../../../utils/adminUi';
import TombolTutupModal from '../common/TombolTutupModal';

// Formulir buat/ubah dataset. Kode tetap setelah dibuat (dirujuk metrik dan audit).
// "Periksa" memvalidasi ke backend tanpa menyimpan dan mengisi daftar kolom keluaran
// untuk saran pilihan filter/tanggal/dimensi.
function IsiFormDataset({ sumberId, awal, onTutup, onTersimpan }) {
  const ubah = Boolean(awal);
  const idKolom = useId();
  const [form, setForm] = useState(() => (awal ? formDariDataset(awal) : formDatasetKosong()));
  const [kolom, setKolom] = useState(() => awal?.kolom || []);
  const [sql, setSql] = useState(() => awal?.sql || '');
  const [galat, setGalat] = useState([]);
  const [sibuk, setSibuk] = useState('');
  const disahkan = (awal?.metrik || []).filter((m) => m.status === 'disahkan').length;

  const set = (kunci, nilai) => setForm((f) => ({ ...f, [kunci]: nilai }));
  const setBaris = (daftar, i, ubahan) => setForm((f) => ({
    ...f, [daftar]: f[daftar].map((b, j) => (j === i ? { ...b, ...ubahan } : b)),
  }));
  const hapusBaris = (daftar, i) => setForm((f) => ({ ...f, [daftar]: f[daftar].filter((_, j) => j !== i) }));

  const periksa = async () => {
    const { payload, galat: g } = payloadDataset({ ...form, kode: ubah ? awal.kode : form.kode });
    if (g.length) { setGalat(g); return; }
    setSibuk('periksa');
    setGalat([]);
    try {
      const hasil = await api.periksaKatalogDataset(sumberId, payload);
      setKolom(hasil.kolom || []);
      setSql(hasil.sql || '');
    } catch (error) {
      setSql('');
      setGalat([pesanGalatApi(error, 'Definisi gagal diperiksa.')]);
    } finally {
      setSibuk('');
    }
  };

  const simpan = async (event) => {
    event.preventDefault();
    const { payload, galat: g } = payloadDataset(form, { ubah });
    if (g.length) { setGalat(g); return; }
    setSibuk('simpan');
    setGalat([]);
    try {
      const hasil = ubah
        ? await api.ubahKatalogDataset(awal.id, payload)
        : await api.buatKatalogDataset(sumberId, payload);
      onTersimpan(hasil);
    } catch (error) {
      setGalat([pesanGalatApi(error, 'Dataset gagal disimpan.')]);
      setSibuk('');
    }
  };

  return (
    <form onSubmit={simpan} className="relative w-full space-y-4 rounded-lg bg-surface p-5 shadow-lg">
      <TombolTutupModal onClick={onTutup} />
      <div className="pr-8">
        <h3 id="judul-form-dataset" className="text-sm font-semibold text-ink">
          {ubah ? `Ubah dataset · ${awal.kode}` : 'Dataset baru'}
        </h3>
        <p className="mt-1 text-xs leading-relaxed text-muted">
          Dataset adalah sumber data terkurasi: tabel dan join tetap, filter wajib yang selalu
          berlaku, serta kolom tanggal dan dimensi yang boleh dipakai AI.
        </p>
      </div>

      {ubah && disahkan > 0 && (
        <p className="rounded-md border border-warning/40 bg-warning/5 px-3 py-2 text-xs text-ink">
          Mengubah sumber, filter, kolom tanggal, grain, atau dimensi menaikkan versi dan
          mengembalikan {disahkan} metrik yang sudah disahkan ke draf. Mengubah nama atau
          deskripsi saja tidak.
        </p>
      )}

      <div className="grid gap-3 sm:grid-cols-2">
        <label className={LABEL}>Kode
          <input value={ubah ? awal.kode : form.kode} disabled={ubah} autoFocus={!ubah}
            onChange={(e) => set('kode', e.target.value)} placeholder="penjualan_unit_valid"
            className={INPUT_MONO} />
        </label>
        <label className={LABEL}>Nama
          <input value={form.nama} onChange={(e) => set('nama', e.target.value)}
            placeholder="Penjualan unit valid" className={INPUT} />
        </label>
      </div>
      <label className={LABEL}>Grain: arti satu baris
        <input value={form.grain} onChange={(e) => set('grain', e.target.value)}
          placeholder="satu unit kendaraan terjual" className={INPUT} />
      </label>
      <label className={LABEL}>Domain kesiapan
        <select value={form.domain} onChange={(e) => set('domain', e.target.value)} className={INPUT}>
          <option value="">Tidak dihitung untuk kesiapan</option>
          {DOMAIN_KESIAPAN.map((d) => <option key={d.nilai} value={d.nilai}>{d.label}</option>)}
        </select>
        <span className="mt-1 block font-normal">
          Dataset ini menjadi acuan status Siap/Sebagian/Belum untuk domain yang dipilih.
        </span>
      </label>
      <label className={LABEL}>Deskripsi (opsional)
        <textarea value={form.deskripsi} onChange={(e) => set('deskripsi', e.target.value)} rows={2}
          className={INPUT} />
      </label>
      <label className={LABEL}>Sumber: FROM dan JOIN saja
        <textarea value={form.sumber_sql_from} onChange={(e) => set('sumber_sql_from', e.target.value)}
          rows={3} spellCheck={false} className={INPUT_MONO}
          placeholder="untt_penjualan p LEFT JOIN untm_salesman s ON s.kode = p.kode_salesman" />
        <span className="mt-1 block font-normal">
          Tanpa WHERE, subquery, atau fungsi. Syarat join hanya kolom = kolom/nilai yang digabung AND.
        </span>
      </label>

      <datalist id={idKolom}>
        {kolom.map((k) => <option key={k.nama} value={k.nama}>{`${k.tabel}.${k.kolom}`}</option>)}
      </datalist>

      <fieldset className="space-y-2">
        <legend className={LABEL}>Filter wajib: selalu diterapkan pada setiap pertanyaan</legend>
        {form.filter.map((f, i) => {
          const op = infoOperator(f.operator);
          return (
            <div key={i} className="flex flex-wrap items-center gap-2">
              <input aria-label={`Kolom filter ${i + 1}`} list={idKolom} value={f.kolom}
                onChange={(e) => setBaris('filter', i, { kolom: e.target.value })} placeholder="kolom"
                className={`${INPUT_MONO_DASAR} w-40 flex-none`} />
              <select aria-label={`Operator filter ${i + 1}`} value={f.operator}
                onChange={(e) => setBaris('filter', i, { operator: e.target.value })}
                className={`${INPUT_DASAR} w-auto flex-none text-xs`}>
                {OPERATOR_FILTER.map((o) => <option key={o.nilai} value={o.nilai}>{o.label}</option>)}
              </select>
              <input aria-label={`Nilai filter ${i + 1}`} value={op.butuhNilai ? f.nilai : ''}
                disabled={!op.butuhNilai} onChange={(e) => setBaris('filter', i, { nilai: e.target.value })}
                placeholder={op.daftar ? "A, B, '01'" : op.butuhNilai ? 'nilai' : '—'}
                className={`${INPUT_MONO_DASAR} min-w-0 flex-1`} />
              <button type="button" onClick={() => hapusBaris('filter', i)} className={TOMBOL_IKON}
                aria-label={`Hapus filter ${i + 1}`}><Trash2 size={14} /></button>
            </div>
          );
        })}
        <button type="button" className={TOMBOL}
          onClick={() => set('filter', [...form.filter, { kolom: '', operator: 'bukan_benar', nilai: '' }])}>
          <Plus size={13} aria-hidden="true" /> Tambah filter
        </button>
        <p className="text-[11px] text-muted">
          Angka dan true/false dikenali otomatis; beri kutip untuk memaksa teks, mis. &apos;01&apos;.
        </p>
      </fieldset>

      <label className={LABEL}>Kolom tanggal utama (opsional)
        <input list={idKolom} value={form.kolom_tanggal} onChange={(e) => set('kolom_tanggal', e.target.value)}
          placeholder="tanggal" className={`${INPUT_MONO_DASAR} mt-1 block w-full sm:w-60`} />
      </label>

      <fieldset className="space-y-2">
        <legend className={LABEL}>Dimensi: kolom yang boleh dipakai untuk mengelompokkan</legend>
        {form.dimensi.map((d, i) => (
          <div key={i} className="flex flex-wrap items-center gap-2">
            <input aria-label={`Kolom dimensi ${i + 1}`} list={idKolom} value={d.kolom}
              onChange={(e) => setBaris('dimensi', i, { kolom: e.target.value })} placeholder="kolom"
              className={`${INPUT_MONO_DASAR} w-48 flex-none`} />
            <input aria-label={`Label dimensi ${i + 1}`} value={d.label}
              onChange={(e) => setBaris('dimensi', i, { label: e.target.value })} placeholder="label tampilan"
              className={`${INPUT_DASAR} min-w-0 flex-1`} />
            <button type="button" onClick={() => hapusBaris('dimensi', i)} className={TOMBOL_IKON}
              aria-label={`Hapus dimensi ${i + 1}`}><Trash2 size={14} /></button>
          </div>
        ))}
        <button type="button" className={TOMBOL}
          onClick={() => set('dimensi', [...form.dimensi, { kolom: '', label: '' }])}>
          <Plus size={13} aria-hidden="true" /> Tambah dimensi
        </button>
      </fieldset>

      {galat.length > 0 && (
        <ul role="alert" className="space-y-1 rounded-md border border-error/20 bg-error/5 px-3 py-2 text-xs text-error">
          {galat.map((g) => <li key={g}>{g}</li>)}
        </ul>
      )}

      {sql && (
        <div className="space-y-1">
          <p className={LABEL}>SQL tersusun ({kolom.length} kolom keluaran)</p>
          <pre className="max-h-40 overflow-auto whitespace-pre-wrap break-all rounded-md bg-surface-soft p-2 font-mono text-[11px] text-ink">{sql}</pre>
        </div>
      )}

      <div className={`${kelasFooterForm} flex-wrap`}>
        <button type="button" onClick={onTutup} disabled={Boolean(sibuk)} className={TOMBOL}>Batal</button>
        <button type="button" onClick={periksa} disabled={Boolean(sibuk)} className={TOMBOL}>
          {sibuk === 'periksa' ? <Loader2 size={13} className="animate-spin" aria-hidden="true" /> : <ScanSearch size={13} aria-hidden="true" />}
          Periksa
        </button>
        <button type="submit" disabled={Boolean(sibuk)} className={TOMBOL_UTAMA}>
          {sibuk === 'simpan' && <Loader2 size={13} className="animate-spin" aria-hidden="true" />}
          {ubah ? 'Simpan perubahan' : 'Buat dataset'}
        </button>
      </div>
    </form>
  );
}

export default function FormDataset({ open, sumberId, awal, onTutup, onTersimpan }) {
  return (
    <ModalFrame open={open} onClose={onTutup} labelId="judul-form-dataset" tutupDiLatar={false}
      panelClassName="max-w-2xl max-h-[calc(100vh-2rem)] overflow-y-auto">
      {open && <IsiFormDataset key={awal?.id ?? 'baru'} sumberId={sumberId} awal={awal}
        onTutup={onTutup} onTersimpan={onTersimpan} />}
    </ModalFrame>
  );
}
