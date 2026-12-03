import { useCallback, useEffect, useMemo, useState } from 'react';
import { Loader2, Search } from 'lucide-react';

import { api } from '../../../services/api';
import { notify } from '../../../utils/notification';
import { pesanGalatApi } from '../../../utils/katalogData';
import useDebounce from '../../../hooks/useDebounce';
import ResourceError from '../common/ResourceError';
import { BADGE, INPUT, INPUT_DASAR, LABEL, TOMBOL, TOMBOL_UTAMA } from './gaya';

const KUNCI_TABEL = '';

function EditorTabel({ sumberId, nama, onBerubah }) {
  const [objek, setObjek] = useState(null);
  const [galat, setGalat] = useState('');
  const [draf, setDraf] = useState({});
  const [sibuk, setSibuk] = useState(false);
  const [muatUlang, setMuatUlang] = useState(0);

  useEffect(() => {
    const ctrl = new AbortController();
    api.getKatalogTabel(sumberId, nama, ctrl.signal)
      .then((data) => {
        setObjek(data);
        setGalat('');
        setDraf({});
      })
      .catch((error) => {
        if (!ctrl.signal.aborted) setGalat(pesanGalatApi(error, 'Kolom tabel gagal dimuat.'));
      });
    return () => ctrl.abort();
  }, [sumberId, nama, muatUlang]);

  const asli = useMemo(() => {
    if (!objek) return {};
    const peta = { [KUNCI_TABEL]: objek.deskripsi || '' };
    for (const k of objek.kolom) peta[k.nama] = k.deskripsi || '';
    return peta;
  }, [objek]);

  const berubah = Object.keys(draf).filter((k) => draf[k].trim() !== (asli[k] || '').trim());

  const simpan = async () => {
    setSibuk(true);
    let gagal = 0;
    for (const kunci of berubah) {
      const teks = draf[kunci].trim();
      const sasaran = { tabel: objek.tabel, kolom: kunci === KUNCI_TABEL ? null : kunci };
      try {
        if (teks) await api.simpanKatalogDeskripsi(sumberId, { ...sasaran, deskripsi: teks });
        else await api.hapusKatalogDeskripsi(sumberId, sasaran);
      } catch (error) {
        gagal += 1;
        notify.error(`${kunci || objek.tabel}: ${pesanGalatApi(error, 'gagal disimpan.')}`);
      }
    }
    setSibuk(false);
    if (berubah.length - gagal > 0) notify.success(`${berubah.length - gagal} deskripsi disimpan.`);
    setMuatUlang((v) => v + 1);
    onBerubah();
  };

  if (galat) return <ResourceError title={`Tabel ${nama} gagal dimuat`} description={galat} onRetry={() => setMuatUlang((v) => v + 1)} />;
  if (!objek) {
    return <p className="flex items-center gap-2 px-1 py-6 text-xs text-muted"><Loader2 size={13} className="animate-spin" aria-hidden="true" /> Memuat kolom</p>;
  }

  const nilai = (kunci) => (kunci in draf ? draf[kunci] : asli[kunci] || '');
  const ubah = (kunci, teks) => setDraf((d) => ({ ...d, [kunci]: teks }));

  return (
    <section className="rounded-lg border border-hairline bg-surface">
      <header className="flex flex-wrap items-center justify-between gap-2 border-b border-hairline px-4 py-3">
        <h3 className="flex items-center gap-2 text-sm font-semibold text-ink">
          <span className="font-mono">{objek.tabel}</span>
          <span className={`${BADGE} border-hairline font-normal text-muted`}>{objek.tipe}</span>
        </h3>
        <div className="flex items-center gap-2">
          {berubah.length > 0 && <span className="text-xs text-muted tabular-nums">{berubah.length} belum disimpan</span>}
          <button type="button" onClick={() => setDraf({})} disabled={sibuk || !berubah.length} className={TOMBOL}>Batalkan</button>
          <button type="button" onClick={simpan} disabled={sibuk || !berubah.length} className={TOMBOL_UTAMA}>
            {sibuk && <Loader2 size={13} className="animate-spin" aria-hidden="true" />} Simpan
          </button>
        </div>
      </header>
      <div className="space-y-3 px-4 py-3">
        <label className={LABEL}>Deskripsi tabel
          <textarea value={nilai(KUNCI_TABEL)} onChange={(e) => ubah(KUNCI_TABEL, e.target.value)} rows={2}
            maxLength={1000} placeholder="Apa isi tabel ini dan kapan dipakai" className={INPUT} />
        </label>
        <p className="text-[11px] text-muted">Kosongkan deskripsi lalu simpan untuk menghapusnya.</p>
      </div>
      <table className="w-full border-t border-hairline text-sm">
        <thead>
          <tr className="text-left text-[11px] text-muted">
            <th scope="col" className="w-1/3 px-4 py-2 font-medium">Kolom</th>
            <th scope="col" className="px-4 py-2 font-medium">Deskripsi</th>
          </tr>
        </thead>
        <tbody>
          {objek.kolom.map((k) => {
            const kotor = berubah.includes(k.nama);
            return (
              <tr key={k.nama} className="border-t border-hairline align-top">
                <th scope="row" className="break-all px-4 py-2 text-left font-mono text-xs font-normal text-ink">
                  {k.nama}{kotor && <span className="ml-1 text-primary" aria-label="belum disimpan">•</span>}
                </th>
                <td className="px-4 py-1.5">
                  <input aria-label={`Deskripsi kolom ${k.nama}`} value={nilai(k.nama)} maxLength={1000}
                    onChange={(e) => ubah(k.nama, e.target.value)}
                    className={`${INPUT_DASAR} w-full py-1.5`} />
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </section>
  );
}

export default function DeskripsiPanel({ sumberId }) {
  const [cari, setCari] = useState('');
  const cariDebounce = useDebounce(cari.trim(), 300);
  const [hasilCari, setHasilCari] = useState(null);
  const [terisi, setTerisi] = useState(null);
  const [galat, setGalat] = useState('');
  const [pilih, setPilih] = useState('');
  const [versi, setVersi] = useState(0);
  const segarkan = useCallback(() => setVersi((v) => v + 1), []);

  useEffect(() => {
    const ctrl = new AbortController();
    api.getKatalogDeskripsi(sumberId, ctrl.signal)
      .then((data) => { setTerisi(data.items || []); setGalat(''); })
      .catch((error) => {
        if (!ctrl.signal.aborted) setGalat(pesanGalatApi(error, 'Daftar deskripsi gagal dimuat.'));
      });
    return () => ctrl.abort();
  }, [sumberId, versi]);

  useEffect(() => {
    if (cariDebounce.length < 2) return undefined;
    const ctrl = new AbortController();
    api.getKategoriKatalog(sumberId, { cari: cariDebounce, limit: 30 }, ctrl.signal)
      .then((data) => setHasilCari({ kunci: cariDebounce, items: data.items || [] }))
      .catch(() => { if (!ctrl.signal.aborted) setHasilCari({ kunci: cariDebounce, items: [], galat: true }); });
    return () => ctrl.abort();
  }, [sumberId, cariDebounce]);

  const ringkasan = useMemo(() => {
    const peta = new Map();
    for (const d of terisi || []) {
      const r = peta.get(d.tabel) || { tabel: d.tabel, tabelTerisi: false, kolom: 0 };
      if (d.kolom) r.kolom += 1; else r.tabelTerisi = true;
      peta.set(d.tabel, r);
    }
    return [...peta.values()];
  }, [terisi]);

  const daftarCari = cariDebounce.length >= 2 && hasilCari?.kunci === cariDebounce ? hasilCari : null;

  return (
    <div className="grid gap-4 lg:grid-cols-[18rem_minmax(0,1fr)]">
      <div className="space-y-4 self-start">
        <section className="rounded-lg border border-hairline bg-surface">
          <header className="border-b border-hairline px-4 py-3">
            <h3 className="text-sm font-semibold text-ink">Cari tabel atau view</h3>
            <p className="mt-1 text-xs text-muted">Dari katalog skema sumber ini.</p>
          </header>
          <div className="p-3">
            <label className="relative block">
              <span className="sr-only">Nama tabel</span>
              <Search size={14} className="pointer-events-none absolute left-2.5 top-1/2 -translate-y-1/2 text-muted" aria-hidden="true" />
              <input value={cari} onChange={(e) => setCari(e.target.value)} placeholder="mis. penjualan"
                className={`${INPUT_DASAR} w-full pl-8`} />
            </label>
            {daftarCari && (
              <ul className="mt-2 max-h-64 overflow-y-auto">
                {daftarCari.galat && <li className="px-2 py-1 text-xs text-error">Pencarian gagal.</li>}
                {!daftarCari.galat && daftarCari.items.length === 0 && <li className="px-2 py-1 text-xs text-muted">Tidak ada tabel cocok.</li>}
                {daftarCari.items.map((t) => (
                  <li key={t.tabel}>
                    <button type="button" onClick={() => setPilih(t.tabel)}
                      className="flex w-full items-center gap-2 rounded px-2 py-1.5 text-left text-xs hover:bg-surface-soft focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary/40">
                      <span className="truncate font-mono text-ink">{t.tabel}</span>
                      <span className="ml-auto text-[11px] text-muted">{t.tipe}</span>
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </section>

        <section className="rounded-lg border border-hairline bg-surface">
          <header className="border-b border-hairline px-4 py-3">
            <h3 className="text-sm font-semibold text-ink">Sudah dideskripsikan</h3>
          </header>
          {galat && <div className="p-3"><ResourceError title="Deskripsi gagal dimuat" description={galat} onRetry={segarkan} /></div>}
          {!galat && terisi === null && <p className="px-4 py-4 text-xs text-muted">Memuat…</p>}
          {!galat && terisi?.length === 0 && <p className="px-4 py-4 text-xs text-muted">Belum ada deskripsi.</p>}
          {ringkasan.length > 0 && (
            <ul className="max-h-72 overflow-y-auto py-1">
              {ringkasan.map((r) => (
                <li key={r.tabel}>
                  <button type="button" onClick={() => setPilih(r.tabel)} aria-current={r.tabel === pilih ? 'true' : undefined}
                    className={`flex w-full items-center gap-2 px-4 py-1.5 text-left text-xs hover:bg-surface-soft focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-primary/40 ${r.tabel === pilih ? 'bg-primary/5' : ''}`}>
                    <span className="truncate font-mono text-ink">{r.tabel}</span>
                    <span className="ml-auto shrink-0 text-[11px] text-muted tabular-nums">
                      {r.tabelTerisi ? 'tabel + ' : ''}{r.kolom} kolom
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>

      <div className="min-w-0">
        {pilih
          ? <EditorTabel key={pilih} sumberId={sumberId} nama={pilih} onBerubah={segarkan} />
          : (
            <p className="rounded-lg border border-dashed border-hairline px-4 py-10 text-center text-xs leading-relaxed text-muted">
              Pilih tabel untuk menulis deskripsi tabel dan kolomnya. Deskripsi membantu AI memahami
              arti kolom yang namanya singkat, mis. hjakhir atau kdcab.
            </p>
          )}
      </div>
    </div>
  );
}
