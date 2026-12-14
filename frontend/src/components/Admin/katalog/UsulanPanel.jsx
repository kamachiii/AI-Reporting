import { useEffect, useState } from 'react';
import { Calculator, Check, Loader2, ScanSearch } from 'lucide-react';

import { api } from '../../../services/api';
import { notify } from '../../../utils/notification';
import {
  KEYAKINAN, barisDampak, payloadPilihan, pesanGalatApi, pilihanDariUsulan,
} from '../../../utils/katalogData';
import useKonfirmasi from '../../../hooks/useKonfirmasi';
import ResourceError from '../common/ResourceError';
import { BADGE, INPUT_MONO, LABEL, TOMBOL, TOMBOL_UTAMA } from './gaya';
import { KerangkaPanelKatalog } from '../common/KerangkaAdmin';

const NADA = {
  success: 'border-success/30 bg-success/5 text-success',
  warning: 'border-warning/40 bg-warning/5 text-warning',
  error: 'border-error/30 bg-error/5 text-error',
  muted: 'border-hairline bg-surface-soft text-muted',
};

const ANGKA = new Intl.NumberFormat('id-ID');
const fmt = (n) => (n == null ? '–' : ANGKA.format(n));

function TabelContoh({ judul, data }) {
  if (!data) return null;
  if (data.status) return <p className="text-xs text-error">{judul}: {data.alasan}</p>;
  const baris = (data.baris || []).slice(0, 5);
  return (
    <div>
      <p className="mb-1 text-[11px] font-medium text-muted">{judul} ({baris.length} baris)</p>
      {baris.length === 0 ? <p className="text-xs text-muted">Tidak ada baris.</p> : (
        <div className="relative overflow-x-auto rounded-md border border-hairline">
          <table className="w-full text-left font-mono text-[11px]">
            <thead className="bg-surface-soft text-muted">
              <tr>{data.kolom.map((k) => <th key={k} scope="col" className="px-2 py-1 font-medium">{k}</th>)}</tr>
            </thead>
            <tbody>
              {baris.map((r, i) => (
                <tr key={i} className="border-t border-hairline">
                  {r.map((v, j) => <td key={data.kolom[j]} className="whitespace-nowrap px-2 py-1 text-ink">{v == null ? 'NULL' : String(v)}</td>)}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

function EditorUsulan({ sumberId, u, onTersimpan }) {
  const [pilihan, setPilihan] = useState(() => pilihanDariUsulan(u));
  const [dampak, setDampak] = useState(null);
  const [sibuk, setSibuk] = useState('');
  const [galat, setGalat] = useState('');
  const { tanya, dialog } = useKonfirmasi();
  const x = u.usulan;

  // Kode/nama tidak mengubah angka; hanya pilihan definisi yang membatalkan hasil dampak.
  const ubah = (kunci, nilai) => {
    setPilihan((p) => ({ ...p, [kunci]: nilai }));
    if (kunci !== 'kode' && kunci !== 'nama') setDampak(null);
  };
  const ubahFilter = (i, isi) => {
    setPilihan((p) => ({ ...p, filter: p.filter.map((f, j) => (j === i ? { ...f, ...isi } : f)) }));
    setDampak(null);
  };

  const hitung = async () => {
    setSibuk('dampak'); setGalat('');
    try {
      setDampak(await api.hitungDampakUsulan(sumberId, payloadPilihan(pilihan)));
    } catch (error) {
      setGalat(pesanGalatApi(error, 'Dampak gagal dihitung.'));
    } finally { setSibuk(''); }
  };

  const simpan = async () => {
    const ok = await tanya({
      judul: 'Simpan sebagai dataset',
      pesan: `Dataset ${pilihan.kode} dibuat dari ${pilihan.tabel} beserta metrik dasar berstatus draf. Metrik baru dipakai AI setelah disahkan.`,
      teksYa: 'Simpan', ragam: 'primary',
    });
    if (!ok) return;
    setSibuk('simpan'); setGalat('');
    try {
      const hasil = await api.konfirmasiUsulan(sumberId, payloadPilihan(pilihan, u.domain));
      notify.success(`Dataset ${hasil.kode} disimpan dengan metrik draf.`);
      onTersimpan(hasil);
    } catch (error) {
      setGalat(pesanGalatApi(error, 'Dataset gagal disimpan.'));
    } finally { setSibuk(''); }
  };

  const nullBelumDipilih = pilihan.filter.some((f) => f.aktif && f.perluPilihNull && !f.dipilih);
  const baris = barisDampak(dampak?.dampak);

  return (
    <div className="space-y-4 border-t border-hairline pt-4">
      <div className="grid gap-3 md:grid-cols-3">
        <label className={LABEL}>Tabel sumber
          <input className={INPUT_MONO} value={pilihan.tabel} readOnly aria-readonly="true" />
        </label>
        <label className={LABEL}>Kolom tanggal acuan
          <select className={INPUT_MONO} value={pilihan.kolom_tanggal} onChange={(e) => ubah('kolom_tanggal', e.target.value)}>
            {[x.kolom_tanggal, ...(x.alternatif_tanggal || [])].filter(Boolean).map((k) => <option key={k} value={k}>{k}</option>)}
          </select>
        </label>
        <label className={LABEL}>Kolom nominal
          <select className={INPUT_MONO} value={pilihan.kolom_nominal} onChange={(e) => ubah('kolom_nominal', e.target.value)}>
            <option value="">(tanpa nominal)</option>
            {[x.kolom_nominal, ...(x.alternatif_nominal || [])].filter(Boolean).map((k) => <option key={k} value={k}>{k}</option>)}
          </select>
        </label>
      </div>

      <fieldset className="space-y-2">
        <legend className={LABEL}>Filter transaksi tidak sah</legend>
        {pilihan.filter.length === 0 && <p className="text-xs text-muted">Tidak ada flag batal/retur yang dikenali di tabel ini.</p>}
        {pilihan.filter.map((f, i) => (
          <div key={f.kolom} className="rounded-md border border-hairline px-3 py-2">
            <label className="flex items-center gap-2 text-xs text-ink">
              <input type="checkbox" checked={f.aktif} onChange={(e) => ubahFilter(i, { aktif: e.target.checked })} />
              Buang baris dengan <span className="font-mono">{f.kolom}</span> bernilai benar
              {f.sebaran && (
                <span className="text-muted">
                  · benar {fmt(f.sebaran.true)}, salah {fmt(f.sebaran.false)}, NULL {fmt(f.sebaran.null)}
                </span>
              )}
            </label>
            {f.aktif && f.perluPilihNull && (
              <div role="radiogroup" aria-label={`Arti NULL pada ${f.kolom}`} className="mt-2 flex flex-wrap gap-4 pl-6 text-xs text-ink">
                <span className="text-warning">Ada nilai NULL; pilih artinya:</span>
                {[['bukan_benar', 'NULL dianggap sah'], ['=', 'NULL dibuang']].map(([op, label]) => (
                  <label key={op} className="flex items-center gap-1.5">
                    <input type="radio" name={`null-${u.domain}-${f.kolom}`} checked={f.dipilih && f.operator === op}
                      onChange={() => ubahFilter(i, { operator: op, dipilih: true })} />
                    {label}
                  </label>
                ))}
              </div>
            )}
          </div>
        ))}
      </fieldset>

      <div className="flex flex-wrap items-center gap-2">
        <button type="button" className={TOMBOL} disabled={Boolean(sibuk) || !pilihan.kolom_tanggal} onClick={hitung}>
          {sibuk === 'dampak' ? <Loader2 size={13} className="animate-spin" aria-hidden="true" /> : <Calculator size={13} aria-hidden="true" />}
          Hitung dampak
        </button>
        <span className="text-xs text-muted">Membaca database sumber (baca-saja, lewat verifier).</span>
      </div>

      {galat && <p role="alert" className="text-xs text-error">{galat}</p>}

      {dampak && (
        <div className="space-y-3">
          {dampak.dampak?.status ? <p className="text-xs text-error">{dampak.dampak.alasan}</p> : (
            <div className="relative overflow-x-auto rounded-md border border-hairline">
              <table className="w-full text-right text-xs">
                <thead className="bg-surface-soft text-[11px] text-muted">
                  <tr>
                    <th scope="col" className="px-3 py-2 text-left font-medium">Tahun</th>
                    <th scope="col" className="px-3 py-2 font-medium">Semua baris</th>
                    <th scope="col" className="px-3 py-2 font-medium">Sah</th>
                    <th scope="col" className="px-3 py-2 font-medium">Dibuang filter</th>
                    {pilihan.kolom_nominal && <th scope="col" className="px-3 py-2 font-medium">Nominal sah</th>}
                  </tr>
                </thead>
                <tbody className="tabular-nums">
                  {baris.map((b) => (
                    <tr key={b.tahun} className="border-t border-hairline">
                      <td className="px-3 py-1.5 text-left text-ink">{b.tahun === 'null' ? 'Tanpa tanggal' : b.tahun}</td>
                      <td className="px-3 py-1.5 text-muted">{fmt(b.jumlahSemua)}</td>
                      <td className="px-3 py-1.5 text-ink">{fmt(b.jumlahSah)}</td>
                      <td className="px-3 py-1.5 text-muted">{fmt(b.dibuang)}</td>
                      {pilihan.kolom_nominal && <td className="px-3 py-1.5 text-ink">{fmt(b.nominalSah)}</td>}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          <div className="grid gap-3 lg:grid-cols-2">
            <TabelContoh judul="Contoh baris yang dihitung" data={dampak.contoh_sah} />
            <TabelContoh judul="Contoh baris yang dibuang filter" data={dampak.contoh_dibuang} />
          </div>
        </div>
      )}

      <div className="grid gap-3 border-t border-hairline pt-4 md:grid-cols-[minmax(0,14rem)_minmax(0,1fr)_auto] md:items-end">
        <label className={LABEL}>Kode dataset
          <input className={INPUT_MONO} value={pilihan.kode} onChange={(e) => ubah('kode', e.target.value)} />
        </label>
        <label className={LABEL}>Nama dataset
          <input className={INPUT_MONO.replace('font-mono ', '')} value={pilihan.nama} onChange={(e) => ubah('nama', e.target.value)} />
        </label>
        <button type="button" className={TOMBOL_UTAMA} disabled={Boolean(sibuk) || !dampak || nullBelumDipilih} onClick={simpan}>
          {sibuk === 'simpan' ? <Loader2 size={13} className="animate-spin" aria-hidden="true" /> : <Check size={13} aria-hidden="true" />}
          Simpan sebagai dataset
        </button>
      </div>
      {(!dampak || nullBelumDipilih) && (
        <p className="text-xs text-muted">
          {nullBelumDipilih ? 'Pilih arti NULL untuk setiap filter yang ditandai sebelum menyimpan.' : 'Hitung dampak dulu supaya angka dan contoh baris terlihat sebelum menyimpan.'}
        </p>
      )}
      {dialog}
    </div>
  );
}

// Usulan dataset per domain dari snapshot skema dan profil data (Fase 2.2-2.3). Admin memilih tabel, tanggal,
// nominal, dan arti NULL; menyimpan membuat dataset + metrik draf. Pengesahan tetap di bagian Dataset & metrik.
export default function UsulanPanel({ sumberId, onTersimpan }) {
  const [items, setItems] = useState(null);
  const [galat, setGalat] = useState('');
  const [versi, setVersi] = useState(0);
  const [buka, setBuka] = useState('');
  const [profil, setProfil] = useState(false);

  useEffect(() => {
    const ctrl = new AbortController();
    api.getUsulanDefinisi(sumberId, ctrl.signal)
      .then((data) => { setItems(data.items || []); setGalat(''); })
      .catch((error) => { if (!ctrl.signal.aborted) setGalat(pesanGalatApi(error, 'Usulan gagal dimuat.')); });
    return () => ctrl.abort();
  }, [sumberId, versi]);

  const perluProfil = [...new Set((items || []).flatMap((u) => u.perlu_profil || []))];

  const jalankanProfil = async () => {
    setProfil(true);
    try {
      for (let i = 0; i < perluProfil.length; i += 10) {
        await api.jalankanProfilData(sumberId, perluProfil.slice(i, i + 10));
      }
      notify.success(`${perluProfil.length} tabel diprofil.`);
      setVersi((v) => v + 1);
    } catch (error) {
      notify.error(pesanGalatApi(error, 'Profil data gagal dijalankan.'));
    } finally { setProfil(false); }
  };

  if (galat) return <ResourceError title="Usulan gagal dimuat" description={galat} onRetry={() => setVersi((v) => v + 1)} />;
  if (!items) return <KerangkaPanelKatalog label="Memuat usulan…" isi="kartu" />;

  return (
    <section className="space-y-4">
      <div className="flex flex-wrap items-start justify-between gap-3 rounded-lg border border-hairline bg-surface p-4">
        <div>
          <h3 className="text-sm font-semibold text-ink">Usulan definisi per domain</h3>
          <p className="mt-1 max-w-2xl text-xs leading-relaxed text-muted">
            Disusun dari struktur skema dan profil data. Periksa angkanya terhadap laporan resmi dealer sebelum
            menyimpan; usulan bukan definisi resmi sampai Anda menyimpannya dan mengesahkan metriknya.
          </p>
        </div>
        {perluProfil.length > 0 && (
          <button type="button" className={TOMBOL} disabled={profil} onClick={jalankanProfil}>
            {profil ? <Loader2 size={13} className="animate-spin" aria-hidden="true" /> : <ScanSearch size={13} aria-hidden="true" />}
            Profil {perluProfil.length} tabel kandidat
          </button>
        )}
      </div>

      {items.map((u) => {
        const x = u.usulan;
        const k = x ? KEYAKINAN[x.keyakinan] || KEYAKINAN.rendah : null;
        return (
          <article key={u.domain} className="space-y-3 rounded-lg border border-hairline bg-surface p-4">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div className="space-y-1">
                <h4 className="text-sm font-semibold text-ink">{u.label}</h4>
                {x ? (
                  <p className="text-xs text-muted">
                    <span className="font-mono text-ink">{x.tabel}</span>
                    {' · '}tanggal <span className="font-mono">{x.kolom_tanggal || '–'}</span>
                    {' · '}nominal <span className="font-mono">{x.kolom_nominal || '–'}</span>
                    {x.jumlah_baris != null && <> · {fmt(x.jumlah_baris)} baris</>}
                  </p>
                ) : <p className="text-xs text-muted">Tidak ada tabel kandidat di skema ini.</p>}
                {x?.alasan?.length > 0 && <p className="text-[11px] text-muted">Alasan: {x.alasan.join('; ')}</p>}
                {u.alternatif_tabel?.length > 0 && (
                  <p className="text-[11px] text-muted">
                    Alternatif: {u.alternatif_tabel.map((a) => a.tabel).join(', ')}
                  </p>
                )}
              </div>
              <div className="flex items-center gap-2">
                {k && <span className={`${BADGE} ${NADA[k.nada]}`}>{k.label}</span>}
                {x && !x.diprofil && <span className={`${BADGE} ${NADA.muted}`}>Belum diprofil</span>}
                {x && (
                  <button type="button" className={TOMBOL} aria-expanded={buka === u.domain}
                    onClick={() => setBuka(buka === u.domain ? '' : u.domain)}>
                    {buka === u.domain ? 'Tutup' : 'Periksa'}
                  </button>
                )}
              </div>
            </div>
            {buka === u.domain && x && (
              <EditorUsulan key={`${u.domain}-${versi}`} sumberId={sumberId} u={u}
                onTersimpan={(hasil) => { setBuka(''); onTersimpan?.(hasil); }} />
            )}
          </article>
        );
      })}
    </section>
  );
}
