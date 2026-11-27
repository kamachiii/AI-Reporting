import { useEffect, useMemo, useState } from 'react';
import { Loader2, Plus, X } from 'lucide-react';
import { api } from '../../services/api';
import {
  MAKS_GILIRAN_AWAL, MAKS_PERTANYAAN, TIPE_KASUS, formKasusKosong, formKasusKotor, infoTipe,
  pesanGalatEval, periksaFormKasus, susunPayloadKasus,
} from '../../utils/evaluasi';

const KELAS_INPUT = 'w-full rounded-md border border-hairline bg-white px-3 py-2 text-sm text-ink placeholder:text-muted focus-visible:ring-2 focus-visible:ring-primary/40 disabled:opacity-60';

function TabelPratinjau({ hasil }) {
  if (!hasil.baris.length) {
    return <p className="text-sm text-muted">SQL ini berjalan tetapi tidak mengembalikan baris. Pastikan itu memang jawaban yang benar.</p>;
  }
  return (
    <div className="relative overflow-x-auto rounded-md border border-hairline">
      <table className="w-full text-left text-xs">
        <thead className="border-b border-hairline bg-canvas text-muted">
          <tr>{hasil.kolom.map((k) => <th key={k} scope="col" className="px-3 py-1.5 font-medium">{k}</th>)}</tr>
        </thead>
        <tbody className="divide-y divide-hairline">
          {hasil.baris.map((baris, i) => (
            <tr key={i}>
              {baris.map((sel, j) => (
                <td key={j} className="whitespace-nowrap px-3 py-1.5 font-mono tabular-nums text-body">{sel === null ? 'NULL' : String(sel)}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

// Form tambah pertanyaan uji. Kasus yang membawa SQL acuan wajib dipratinjau dengan SQL yang
// sama persis lalu dikonfirmasi benar, karena acuan yang keliru merusak seluruh penilaian.
export default function FormKasusUji({ kode, nonaktif = false, onTersimpan, onKotorBerubah }) {
  const [form, setForm] = useState(() => formKasusKosong('data'));
  const [pratinjau, setPratinjau] = useState(null); // { sql, hasil } milik SQL yang dipratinjau
  const [memuatPratinjau, setMemuatPratinjau] = useState(false);
  const [galatPratinjau, setGalatPratinjau] = useState('');
  const [dikonfirmasi, setDikonfirmasi] = useState(false);
  const [menyimpan, setMenyimpan] = useState(false);
  const [galat, setGalat] = useState('');
  const [berhasil, setBerhasil] = useState('');

  const tipe = infoTipe(form.tipe);
  const sqlBersih = form.sql.trim();
  const sqlDipratinjau = pratinjau && pratinjau.sql === sqlBersih ? pratinjau.sql : null;
  const periksa = useMemo(
    () => periksaFormKasus(form, { sqlDipratinjau, dikonfirmasi }),
    [form, sqlDipratinjau, dikonfirmasi],
  );
  const kotor = formKasusKotor(form);

  useEffect(() => {
    onKotorBerubah?.(kotor);
  }, [kotor, onKotorBerubah]);

  const ubah = (bagian) => {
    setForm((f) => ({ ...f, ...bagian }));
    setBerhasil('');
    setGalat('');
  };

  const pilihTipe = (id) => {
    // Isian yang tidak berlaku untuk tipe baru dibiarkan di memori, tetapi tidak dikirim.
    ubah({ tipe: id, aktif: infoTipe(id).aktifBawaan });
  };

  const ubahSql = (nilai) => {
    ubah({ sql: nilai });
    setDikonfirmasi(false);
    setGalatPratinjau('');
  };

  const jalankanPratinjau = async () => {
    setMemuatPratinjau(true); setGalatPratinjau(''); setDikonfirmasi(false);
    try {
      const hasil = await api.previewEvalSql(kode, sqlBersih);
      setPratinjau({ sql: sqlBersih, hasil });
    } catch (error) {
      setPratinjau(null);
      setGalatPratinjau(pesanGalatEval(error, 'Pratinjau belum berhasil dijalankan.'));
    } finally {
      setMemuatPratinjau(false);
    }
  };

  const simpan = async () => {
    if (!periksa.bisa) return;
    setMenyimpan(true); setGalat(''); setBerhasil('');
    try {
      const kasus = await api.createEvalCase(kode, susunPayloadKasus(form));
      setBerhasil(`Kasus #${kasus.id} disimpan${kasus.aktif ? '' : ' (nonaktif)'}.`);
      setForm(formKasusKosong(form.tipe));
      setPratinjau(null); setDikonfirmasi(false); setGalatPratinjau('');
      onTersimpan?.(kasus);
    } catch (error) {
      setGalat(pesanGalatEval(error, 'Kasus belum berhasil disimpan.'));
    } finally {
      setMenyimpan(false);
    }
  };

  const ubahGiliran = (indeks, nilai) => ubah({ giliran: form.giliran.map((g, i) => (i === indeks ? nilai : g)) });
  const hapusGiliran = (indeks) => {
    const sisa = form.giliran.filter((_, i) => i !== indeks);
    ubah({ giliran: sisa.length ? sisa : [''] });
  };

  const sibuk = nonaktif || menyimpan;

  return (
    <form
      aria-label="Tambah pertanyaan uji"
      onSubmit={(e) => { e.preventDefault(); simpan(); }}
      className="max-w-3xl space-y-5 rounded-lg border border-hairline bg-white p-4"
    >
      <fieldset className="space-y-2" disabled={sibuk}>
        <legend className="text-xs font-medium text-ink">Jenis kasus</legend>
        <div className="grid gap-2 sm:grid-cols-2">
          {TIPE_KASUS.map((t) => (
            <label
              key={t.id}
              className={`flex cursor-pointer gap-2 rounded-md border p-3 text-sm ${form.tipe === t.id ? 'border-primary bg-primary/5' : 'border-hairline'}`}
            >
              <input type="radio" name="tipe-kasus" value={t.id} checked={form.tipe === t.id} onChange={() => pilihTipe(t.id)} className="mt-1" />
              <span>
                <span className="block font-medium text-ink">{t.label}</span>
                <span className="block text-xs text-muted">{t.ringkas}</span>
              </span>
            </label>
          ))}
        </div>
      </fieldset>

      {tipe.perluGiliran && (
        <fieldset className="space-y-2" disabled={sibuk}>
          <legend className="text-xs font-medium text-ink">Pertanyaan sebelumnya</legend>
          <p className="text-xs text-muted">
            Dijalankan lebih dulu dalam percakapan yang sama, urut dari atas. Hanya pertanyaan di bawah yang dinilai.
          </p>
          {form.giliran.map((g, i) => (
            <div key={i} className="flex items-center gap-2">
              <input
                type="text" value={g} maxLength={MAKS_PERTANYAAN} aria-label={`Pertanyaan sebelumnya ${i + 1}`}
                onChange={(e) => ubahGiliran(i, e.target.value)}
                placeholder="mis. Berapa total omzet penjualan unit tahun 2025?"
                className={KELAS_INPUT}
              />
              <button
                type="button" onClick={() => hapusGiliran(i)} aria-label={`Hapus pertanyaan sebelumnya ${i + 1}`}
                className="rounded-md border border-hairline p-2 text-muted hover:text-ink focus-visible:ring-2 focus-visible:ring-primary/40"
              >
                <X size={14} aria-hidden="true" />
              </button>
            </div>
          ))}
          {form.giliran.length < MAKS_GILIRAN_AWAL && (
            <button
              type="button" onClick={() => ubah({ giliran: [...form.giliran, ''] })}
              className="inline-flex items-center gap-1 text-xs font-medium text-primary hover:underline focus-visible:ring-2 focus-visible:ring-primary/40"
            >
              <Plus size={13} aria-hidden="true" />Tambah pertanyaan sebelumnya
            </button>
          )}
        </fieldset>
      )}

      <label className="block text-xs text-muted">
        <span className="mb-1 block font-medium text-ink">{tipe.perluGiliran ? 'Pertanyaan yang dinilai' : 'Pertanyaan'}</span>
        <textarea
          rows={2} value={form.pertanyaan} maxLength={MAKS_PERTANYAAN} disabled={sibuk}
          onChange={(e) => ubah({ pertanyaan: e.target.value })}
          placeholder="Tulis seperti pengguna bertanya di chat"
          className={KELAS_INPUT}
        />
        <span className="mt-1 block text-right font-mono tabular-nums">{form.pertanyaan.length}/{MAKS_PERTANYAAN}</span>
      </label>

      {tipe.perluSql && (
        <div className="space-y-3">
          <label className="block text-xs text-muted">
            <span className="mb-1 block font-medium text-ink">SQL acuan</span>
            <textarea
              rows={6} value={form.sql} disabled={sibuk} spellCheck={false}
              onChange={(e) => ubahSql(e.target.value)}
              placeholder="SELECT ... FROM ... (hanya SELECT; tidak boleh menebak rumus atau arti kode)"
              className={`${KELAS_INPUT} font-mono text-xs`}
            />
          </label>
          <div className="flex flex-wrap items-center gap-3">
            <button
              type="button" onClick={jalankanPratinjau} disabled={sibuk || memuatPratinjau || !sqlBersih}
              className="inline-flex min-h-9 items-center gap-2 rounded-md border border-hairline bg-white px-3 py-1.5 text-sm font-medium text-ink hover:bg-canvas focus-visible:ring-2 focus-visible:ring-primary/40 disabled:cursor-not-allowed disabled:opacity-50"
            >
              {memuatPratinjau && <Loader2 size={14} className="animate-spin" aria-hidden="true" />}
              Pratinjau hasil
            </button>
            <span className="text-xs text-muted">Dijalankan baca-saja di database cabang {kode}. Tidak ada yang disimpan.</span>
          </div>
          {galatPratinjau && <p role="alert" className="rounded-md border border-error/20 bg-error/5 px-3 py-2 text-sm text-ink">{galatPratinjau}</p>}
          {sqlDipratinjau && pratinjau && (
            <div className="space-y-2">
              <p className="text-xs text-muted">
                Hasil acuan ({pratinjau.hasil.jumlah_baris} baris, paling banyak {pratinjau.hasil.batas_baris} baris pertama yang dibandingkan). Urutan baris ikut dinilai.
              </p>
              <TabelPratinjau hasil={pratinjau.hasil} />
              <label className="flex items-start gap-2 text-sm text-ink">
                <input type="checkbox" checked={dikonfirmasi} disabled={sibuk} onChange={(e) => setDikonfirmasi(e.target.checked)} className="mt-1" />
                <span>Saya sudah memeriksa: hasil ini memang jawaban yang benar untuk pertanyaan di atas.</span>
              </label>
            </div>
          )}
          {pratinjau && !sqlDipratinjau && (
            <p className="text-xs text-muted">SQL berubah sejak pratinjau terakhir. Jalankan pratinjau lagi.</p>
          )}
        </div>
      )}

      <div className="grid gap-4 sm:grid-cols-2">
        <label className="block text-xs text-muted">
          <span className="mb-1 block font-medium text-ink">Catatan (opsional)</span>
          <input
            type="text" value={form.catatan} disabled={sibuk}
            onChange={(e) => ubah({ catatan: e.target.value })}
            placeholder="mis. dari audit 15434"
            className={KELAS_INPUT}
          />
        </label>
        <label className="flex items-start gap-2 pt-5 text-sm text-ink">
          <input type="checkbox" checked={form.aktif} disabled={sibuk} onChange={(e) => ubah({ aktif: e.target.checked })} className="mt-1" />
          <span>
            Aktifkan kasus ini
            {form.tipe === 'penolakan' && <span className="block text-xs text-muted">Nonaktif bawaan. Aktifkan hanya bila akan dijalankan dengan akun penguji yang terbatas.</span>}
          </span>
        </label>
      </div>

      {!periksa.bisa && kotor && (
        <ul className="space-y-0.5 text-xs text-muted" aria-label="Yang masih perlu dilengkapi">
          {periksa.alasan.map((a) => <li key={a}>{a}</li>)}
        </ul>
      )}
      {galat && <p role="alert" className="rounded-md border border-error/20 bg-error/5 px-3 py-2 text-sm text-ink">{galat}</p>}
      {berhasil && <p role="status" className="text-sm text-emerald-800">{berhasil}</p>}

      <div className="flex items-center gap-3">
        <button
          type="submit" disabled={sibuk || !periksa.bisa}
          className="inline-flex min-h-10 items-center gap-2 rounded-md bg-primary px-4 py-2 text-sm font-medium text-white focus-visible:ring-2 focus-visible:ring-primary/40 disabled:cursor-not-allowed disabled:opacity-50"
        >
          {menyimpan && <Loader2 size={15} className="animate-spin" aria-hidden="true" />}
          Simpan kasus
        </button>
        {nonaktif && <span className="text-xs text-muted">Menunggu evaluasi yang sedang berjalan selesai.</span>}
      </div>
    </form>
  );
}
