import { useEffect, useId, useState } from 'react';
import { Loader2, Plus, ScanSearch, Trash2 } from 'lucide-react';

import {
  DOMAIN_KESIAPAN, OPERATOR_FILTER, formDariDataset, formDatasetKosong, infoOperator, payloadDataset, pesanGalatApi,
} from '../../../utils/katalogData';
import ModalFrame from '../common/ModalFrame';
import { Input, Label, Select, Textarea } from '../../ui/Kolom';
import Tombol from '../../ui/Tombol';
import { LABEL, TOMBOL_IKON, kelasFooterForm } from '../../ui/gaya';
import TombolTutupModal from '../common/TombolTutupModal';
import useFormDataset from './useFormDataset';

// Formulir buat/ubah dataset. Kode tetap setelah dibuat (dirujuk metrik dan audit).
// "Periksa" memvalidasi ke backend tanpa menyimpan dan mengisi daftar kolom keluaran
// untuk saran pilihan filter/tanggal/dimensi.
function IsiFormDataset({ sumberId, awal, onTutup, onTersimpan, onSibuk }) {
  const ubah = Boolean(awal);
  const { periksa: periksaDefinisi, simpan: simpanDataset } = useFormDataset(sumberId, awal);
  const idKolom = useId();
  const [form, setForm] = useState(() => (awal ? formDariDataset(awal) : formDatasetKosong()));
  const [kolom, setKolom] = useState(() => awal?.kolom || []);
  const [sql, setSql] = useState(() => awal?.sql || '');
  const [galat, setGalat] = useState([]);
  const [sibuk, setSibuk] = useState('');
  const disahkan = (awal?.metrik || []).filter((m) => m.status === 'disahkan').length;

  // Bingkai modal ada di luar isi ini: kabari dia agar Escape ikut terkunci selama periksa/simpan berjalan.
  useEffect(() => {
    onSibuk(Boolean(sibuk));
    return () => onSibuk(false);
  }, [sibuk, onSibuk]);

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
      const hasil = await periksaDefinisi(payload);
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
      const hasil = await simpanDataset(payload);
      onTersimpan(hasil);
    } catch (error) {
      setGalat([pesanGalatApi(error, 'Dataset gagal disimpan.')]);
      setSibuk('');
    }
  };

  return (
    <form onSubmit={simpan} className="relative w-full space-y-4 rounded-lg bg-surface p-5 shadow-lg">
      <TombolTutupModal onClick={onTutup} disabled={Boolean(sibuk)} />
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
        <Label>Kode
          <Input value={ubah ? awal.kode : form.kode} disabled={ubah} autoFocus={!ubah}
            onChange={(e) => set('kode', e.target.value)} placeholder="penjualan_unit_valid"
            mono />
        </Label>
        <Label>Nama
          <Input value={form.nama} onChange={(e) => set('nama', e.target.value)}
            placeholder="Penjualan unit valid" />
        </Label>
      </div>
      <Label>Grain: arti satu baris
        <Input value={form.grain} onChange={(e) => set('grain', e.target.value)}
          placeholder="satu unit kendaraan terjual" />
      </Label>
      <Label>Domain kesiapan
        <Select value={form.domain} onChange={(e) => set('domain', e.target.value)}>
          <option value="">Tidak dihitung untuk kesiapan</option>
          {DOMAIN_KESIAPAN.map((d) => <option key={d.nilai} value={d.nilai}>{d.label}</option>)}
        </Select>
        <span className="mt-1 block font-normal">
          Dataset ini menjadi acuan status Siap/Sebagian/Belum untuk domain yang dipilih.
        </span>
      </Label>
      <Label>Deskripsi (opsional)
        <Textarea value={form.deskripsi} onChange={(e) => set('deskripsi', e.target.value)} rows={2} />
      </Label>
      <Label>Sumber: FROM dan JOIN saja
        <Textarea value={form.sumber_sql_from} onChange={(e) => set('sumber_sql_from', e.target.value)}
          rows={3} spellCheck={false} mono
          placeholder="untt_penjualan p LEFT JOIN untm_salesman s ON s.kode = p.kode_salesman" />
        <span className="mt-1 block font-normal">
          Tanpa WHERE, subquery, atau fungsi. Syarat join hanya kolom = kolom/nilai yang digabung AND.
        </span>
      </Label>

      <datalist id={idKolom}>
        {kolom.map((k) => <option key={k.nama} value={k.nama}>{`${k.tabel}.${k.kolom}`}</option>)}
      </datalist>

      <fieldset className="space-y-2">
        <legend className={LABEL}>Filter wajib: selalu diterapkan pada setiap pertanyaan</legend>
        {form.filter.map((f, i) => {
          const op = infoOperator(f.operator);
          return (
            <div key={i} className="flex flex-wrap items-center gap-2">
              <Input aria-label={`Kolom filter ${i + 1}`} list={idKolom} value={f.kolom}
                onChange={(e) => setBaris('filter', i, { kolom: e.target.value })} placeholder="kolom"
                mono penuh={false} className="w-40 flex-none" />
              <Select aria-label={`Operator filter ${i + 1}`} value={f.operator}
                onChange={(e) => setBaris('filter', i, { operator: e.target.value })}
                penuh={false} className="w-auto flex-none text-xs">
                {OPERATOR_FILTER.map((o) => <option key={o.nilai} value={o.nilai}>{o.label}</option>)}
              </Select>
              <Input aria-label={`Nilai filter ${i + 1}`} value={op.butuhNilai ? f.nilai : ''}
                disabled={!op.butuhNilai} onChange={(e) => setBaris('filter', i, { nilai: e.target.value })}
                placeholder={op.daftar ? "A, B, '01'" : op.butuhNilai ? 'nilai' : '—'}
                mono penuh={false} className="min-w-0 flex-1" />
              <button type="button" onClick={() => hapusBaris('filter', i)} className={TOMBOL_IKON}
                aria-label={`Hapus filter ${i + 1}`}><Trash2 size={14} /></button>
            </div>
          );
        })}
        <Tombol type="button" variasi="sekunder" ukuran="kecil"
          onClick={() => set('filter', [...form.filter, { kolom: '', operator: 'bukan_benar', nilai: '' }])}>
          <Plus size={13} aria-hidden="true" /> Tambah filter
        </Tombol>
        <p className="text-[11px] text-muted">
          Angka dan true/false dikenali otomatis; beri kutip untuk memaksa teks, mis. &apos;01&apos;.
        </p>
      </fieldset>

      <Label>Kolom tanggal utama (opsional)
        <Input list={idKolom} value={form.kolom_tanggal} onChange={(e) => set('kolom_tanggal', e.target.value)}
          placeholder="tanggal" mono penuh={false} className="mt-1 block w-full sm:w-60" />
      </Label>

      <fieldset className="space-y-2">
        <legend className={LABEL}>Dimensi: kolom yang boleh dipakai untuk mengelompokkan</legend>
        {form.dimensi.map((d, i) => (
          <div key={i} className="flex flex-wrap items-center gap-2">
            <Input aria-label={`Kolom dimensi ${i + 1}`} list={idKolom} value={d.kolom}
              onChange={(e) => setBaris('dimensi', i, { kolom: e.target.value })} placeholder="kolom"
              mono penuh={false} className="w-48 flex-none" />
            <Input aria-label={`Label dimensi ${i + 1}`} value={d.label}
              onChange={(e) => setBaris('dimensi', i, { label: e.target.value })} placeholder="label tampilan"
              penuh={false} className="min-w-0 flex-1" />
            <button type="button" onClick={() => hapusBaris('dimensi', i)} className={TOMBOL_IKON}
              aria-label={`Hapus dimensi ${i + 1}`}><Trash2 size={14} /></button>
          </div>
        ))}
        <Tombol type="button" variasi="sekunder" ukuran="kecil"
          onClick={() => set('dimensi', [...form.dimensi, { kolom: '', label: '' }])}>
          <Plus size={13} aria-hidden="true" /> Tambah dimensi
        </Tombol>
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
        <Tombol type="button" onClick={onTutup} disabled={Boolean(sibuk)} variasi="sekunder" ukuran="kecil">Batal</Tombol>
        <Tombol type="button" onClick={periksa} disabled={Boolean(sibuk)} variasi="sekunder" ukuran="kecil">
          {sibuk === 'periksa' ? <Loader2 size={13} className="animate-spin" aria-hidden="true" /> : <ScanSearch size={13} aria-hidden="true" />}
          Periksa
        </Tombol>
        <Tombol type="submit" disabled={Boolean(sibuk)} variasi="utama" ukuran="kecil">
          {sibuk === 'simpan' && <Loader2 size={13} className="animate-spin" aria-hidden="true" />}
          {ubah ? 'Simpan perubahan' : 'Buat dataset'}
        </Tombol>
      </div>
    </form>
  );
}

export default function FormDataset({ open, sumberId, awal, onTutup, onTersimpan }) {
  const [sibuk, setSibuk] = useState(false);
  return (
    <ModalFrame open={open} onClose={onTutup} labelId="judul-form-dataset" tutupDiLatar={false} sibuk={sibuk}
      panelClassName="max-w-2xl max-h-[calc(100vh-2rem)] overflow-y-auto">
      {open && <IsiFormDataset key={awal?.id ?? 'baru'} sumberId={sumberId} awal={awal}
        onTutup={onTutup} onTersimpan={onTersimpan} onSibuk={setSibuk} />}
    </ModalFrame>
  );
}
