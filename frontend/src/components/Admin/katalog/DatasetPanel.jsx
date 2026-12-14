import { useCallback, useEffect, useState } from 'react';
import {
  BadgeCheck, ChevronDown, ChevronRight, History, Pencil, Plus, Trash2, Undo2,
} from 'lucide-react';

import { api } from '../../../services/api';
import { notify } from '../../../utils/notification';
import { infoOperator, pesanGalatApi, teksDariNilai } from '../../../utils/katalogData';
import useKonfirmasi from '../../../hooks/useKonfirmasi';
import ResourceError from '../common/ResourceError';
import FormDataset from './FormDataset';
import FormMetrik from './FormMetrik';
import RiwayatVersi from './RiwayatVersi';
import { BADGE, TOMBOL, TOMBOL_IKON, TOMBOL_UTAMA, badgeStatus } from './gaya';
import { KerangkaPanelDaftar } from '../common/KerangkaAdmin';

function teksFilter(f) {
  const op = infoOperator(f.operator);
  return op.butuhNilai ? `${f.kolom} ${op.label} ${teksDariNilai(f.nilai)}` : `${f.kolom} ${op.label}`;
}

function BarisMetrik({ m, sibuk, onUbah, onSahkan, onCabut, onRiwayat, onHapus }) {
  const [buka, setBuka] = useState(false);
  const [sql, setSql] = useState(null);

  const toggle = async () => {
    const berikut = !buka;
    setBuka(berikut);
    if (berikut && sql === null) {
      try {
        const d = await api.getKatalogMetrikDetail(m.id);
        setSql(d.galat ? { galat: d.galat } : { sql: d.sql });
      } catch (error) {
        setSql({ galat: pesanGalatApi(error, 'SQL pratinjau gagal dimuat.') });
      }
    }
  };

  return (
    <li className="border-b border-hairline last:border-b-0">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1 px-4 py-2.5">
        <button type="button" onClick={toggle} className={TOMBOL_IKON} aria-expanded={buka}
          aria-label={buka ? `Tutup SQL ${m.kode}` : `Lihat SQL ${m.kode}`}>
          {buka ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
        </button>
        <div className="min-w-0 flex-1">
          <p className="flex flex-wrap items-center gap-2 text-sm">
            <span className="font-medium text-ink">{m.nama}</span>
            <span className="font-mono text-xs text-muted">{m.kode}</span>
            <span className={badgeStatus(m.status)}>{m.status}</span>
            {!m.aktif && <span className={`${BADGE} border-hairline text-muted`}>nonaktif</span>}
          </p>
          <p className="mt-0.5 break-all font-mono text-xs text-muted">
            {m.ekspresi} · {m.satuan} · {m.aditif ? 'aditif' : 'tidak aditif'} · v{m.versi}
          </p>
        </div>
        <div className="flex items-center gap-1">
          {m.status === 'disahkan' ? (
            <button type="button" disabled={sibuk} onClick={() => onCabut(m)} className={TOMBOL}>
              <Undo2 size={13} aria-hidden="true" /> Cabut
            </button>
          ) : (
            <button type="button" disabled={sibuk} onClick={() => onSahkan(m)} className={TOMBOL}>
              <BadgeCheck size={13} aria-hidden="true" /> Sahkan
            </button>
          )}
          <button type="button" onClick={() => onUbah(m)} className={TOMBOL_IKON} aria-label={`Ubah metrik ${m.kode}`}><Pencil size={14} /></button>
          <button type="button" onClick={() => onRiwayat(m)} className={TOMBOL_IKON} aria-label={`Riwayat metrik ${m.kode}`}><History size={14} /></button>
          <button type="button" disabled={sibuk} onClick={() => onHapus(m)} className={TOMBOL_IKON} aria-label={`Hapus metrik ${m.kode}`}><Trash2 size={14} /></button>
        </div>
      </div>
      {buka && (
        <div className="px-4 pb-3 pl-12">
          {sql === null && <p className="text-xs text-muted">Memuat SQL…</p>}
          {sql?.galat && <p className="text-xs text-error">{sql.galat}</p>}
          {sql?.sql && (
            <pre className="max-h-40 overflow-auto whitespace-pre-wrap break-all rounded-md bg-surface-soft p-2 font-mono text-[11px] text-ink">{sql.sql}</pre>
          )}
        </div>
      )}
    </li>
  );
}

function DetailDataset({ detail, sibuk, onUbah, onHapus, onRiwayat, onMetrikBaru, aksiMetrik }) {
  const [lihatSql, setLihatSql] = useState(false);
  return (
    <div className="space-y-4">
      <section className="rounded-lg border border-hairline bg-surface">
        <header className="flex flex-wrap items-start justify-between gap-3 border-b border-hairline px-4 py-3">
          <div className="min-w-0">
            <h3 className="flex flex-wrap items-center gap-2 text-sm font-semibold text-ink">
              {detail.nama}
              <span className="font-mono text-xs font-normal text-muted">{detail.kode}</span>
              <span className={`${BADGE} border-hairline text-muted tabular-nums`}>v{detail.versi}</span>
              {!detail.aktif && <span className={`${BADGE} border-hairline text-muted`}>nonaktif</span>}
            </h3>
            <p className="mt-1 text-xs text-muted">Satu baris = {detail.grain}</p>
            {detail.deskripsi && <p className="mt-1 text-xs text-ink">{detail.deskripsi}</p>}
          </div>
          <div className="flex items-center gap-1">
            <button type="button" onClick={onUbah} className={TOMBOL}><Pencil size={13} aria-hidden="true" /> Ubah</button>
            <button type="button" onClick={onRiwayat} className={TOMBOL_IKON} aria-label="Riwayat dataset"><History size={14} /></button>
            <button type="button" disabled={sibuk} onClick={onHapus} className={TOMBOL_IKON} aria-label="Hapus dataset"><Trash2 size={14} /></button>
          </div>
        </header>
        {detail.galat && (
          <p role="alert" className="border-b border-error/20 bg-error/5 px-4 py-2 text-xs text-error">
            Definisi tidak lagi cocok dengan katalog skema: {detail.galat}
          </p>
        )}
        <dl className="grid gap-x-6 gap-y-3 px-4 py-3 text-xs sm:grid-cols-2">
          <div className="sm:col-span-2">
            <dt className="text-muted">Sumber</dt>
            <dd className="mt-0.5 break-all font-mono text-ink">{detail.sumber_sql_from}</dd>
          </div>
          <div>
            <dt className="text-muted">Filter wajib</dt>
            <dd className="mt-0.5 font-mono text-ink">
              {(detail.filter_wajib || []).length
                ? <ul className="space-y-0.5">{detail.filter_wajib.map((f, i) => <li key={i}>{teksFilter(f)}</li>)}</ul>
                : <span className="text-muted">tidak ada</span>}
            </dd>
          </div>
          <div>
            <dt className="text-muted">Kolom tanggal</dt>
            <dd className="mt-0.5 font-mono text-ink">{detail.kolom_tanggal || <span className="text-muted">tidak ada</span>}</dd>
          </div>
          <div className="sm:col-span-2">
            <dt className="text-muted">Dimensi</dt>
            <dd className="mt-0.5 flex flex-wrap gap-1.5">
              {(detail.dimensi || []).length
                ? detail.dimensi.map((d) => (
                  <span key={d.kolom} className={`${BADGE} border-hairline text-ink`}>
                    {d.label || d.kolom}{d.label && <span className="font-mono text-muted">{d.kolom}</span>}
                  </span>))
                : <span className="text-muted">tidak ada</span>}
            </dd>
          </div>
        </dl>
        {detail.sql && (
          <div className="border-t border-hairline px-4 py-2">
            <button type="button" onClick={() => setLihatSql((v) => !v)} aria-expanded={lihatSql}
              className="inline-flex items-center gap-1 text-xs text-muted hover:text-ink">
              {lihatSql ? <ChevronDown size={13} /> : <ChevronRight size={13} />}
              SQL tersusun · {(detail.kolom || []).length} kolom
            </button>
            {lihatSql && (
              <pre className="mt-2 max-h-48 overflow-auto whitespace-pre-wrap break-all rounded-md bg-surface-soft p-2 font-mono text-[11px] text-ink">{detail.sql}</pre>
            )}
          </div>
        )}
      </section>

      <section className="rounded-lg border border-hairline bg-surface">
        <header className="flex flex-wrap items-center justify-between gap-2 border-b border-hairline px-4 py-3">
          <div>
            <h3 className="text-sm font-semibold text-ink">Metrik</h3>
            <p className="text-xs text-muted">Hanya metrik berstatus disahkan yang akan dipakai AI sebagai definisi resmi.</p>
          </div>
          <button type="button" onClick={onMetrikBaru} disabled={Boolean(detail.galat)} className={TOMBOL_UTAMA}
            title={detail.galat ? 'Perbaiki definisi dataset dulu' : undefined}>
            <Plus size={13} aria-hidden="true" /> Metrik baru
          </button>
        </header>
        {(detail.metrik || []).length === 0
          ? <p className="px-4 py-6 text-center text-xs text-muted">Belum ada metrik untuk dataset ini.</p>
          : <ul>{detail.metrik.map((m) => <BarisMetrik key={`${m.id}-${m.versi}-${m.status}`} m={m} sibuk={sibuk} {...aksiMetrik} />)}</ul>}
      </section>
    </div>
  );
}

export default function DatasetPanel({ sumberId }) {
  const [daftar, setDaftar] = useState(null);
  const [galatDaftar, setGalatDaftar] = useState('');
  const [pilihId, setPilihId] = useState(null);
  const [detail, setDetail] = useState(null);
  const [galatDetailRaw, setGalatDetail] = useState(null); // { id, pesan }
  const [versi, setVersi] = useState(0);
  const [formDataset, setFormDataset] = useState(null); // { awal }
  const [formMetrik, setFormMetrik] = useState(null); // { awal }
  const [riwayat, setRiwayat] = useState(null);
  const [sibuk, setSibuk] = useState(false);
  const { tanya, dialog } = useKonfirmasi();

  const segarkan = useCallback(() => setVersi((v) => v + 1), []);

  useEffect(() => {
    const ctrl = new AbortController();
    api.getKatalogDataset(sumberId, ctrl.signal)
      .then((data) => {
        const items = data.items || [];
        setDaftar(items);
        setGalatDaftar('');
        // Panel kanan tidak dibiarkan kosong: tanpa pilihan yang masih ada, pilih dataset pertama.
        setPilihId((lama) => (items.some((d) => d.id === lama) ? lama : (items[0]?.id ?? null)));
      })
      .catch((error) => {
        if (!ctrl.signal.aborted) setGalatDaftar(pesanGalatApi(error, 'Daftar dataset gagal dimuat.'));
      });
    return () => ctrl.abort();
  }, [sumberId, versi]);

  useEffect(() => {
    if (!pilihId) return undefined;
    const ctrl = new AbortController();
    api.getKatalogDatasetDetail(pilihId, ctrl.signal)
      .then((data) => { setDetail(data); setGalatDetail(null); })
      .catch((error) => {
        if (!ctrl.signal.aborted) setGalatDetail({ id: pilihId, pesan: pesanGalatApi(error, 'Detail dataset gagal dimuat.') });
      });
    return () => ctrl.abort();
  }, [pilihId, versi]);

  const jalankan = async (aksi, pesanSukses, bawaanGalat) => {
    setSibuk(true);
    try {
      const hasil = await aksi();
      if (pesanSukses) notify.success(typeof pesanSukses === 'function' ? pesanSukses(hasil) : pesanSukses);
      segarkan();
      return hasil;
    } catch (error) {
      notify.error(pesanGalatApi(error, bawaanGalat));
      return null;
    } finally {
      setSibuk(false);
    }
  };

  const hapusDataset = async () => {
    if (!(await tanya({
      judul: 'Hapus dataset',
      pesan: `Hapus dataset ${detail.kode}? Dataset yang masih punya metrik tidak bisa dihapus; hapus metriknya dulu. Riwayat versi tetap tersimpan.`,
      teksYa: 'Hapus',
    }))) return;
    const hasil = await jalankan(() => api.hapusKatalogDataset(detail.id), `Dataset ${detail.kode} dihapus.`,
      'Dataset gagal dihapus.');
    if (hasil) { setPilihId(null); setDetail(null); }
  };

  const aksiMetrik = {
    onUbah: (m) => setFormMetrik({ awal: m }),
    onRiwayat: (m) => setRiwayat({ entitas: 'metrik', id: m.id, judul: m.kode }),
    onSahkan: async (m) => {
      if (!(await tanya({
        judul: 'Sahkan metrik',
        pesan: `Sahkan ${m.kode} (${m.ekspresi}) atas dataset ${detail.kode} v${detail.versi}? Setelah disahkan, metrik ini menjadi definisi resmi. Perubahan ekspresi atau definisi dataset nanti mengembalikannya ke draf.`,
        teksYa: 'Sahkan',
        ragam: 'primary',
      }))) return;
      await jalankan(() => api.sahkanKatalogMetrik(m.id), `Metrik ${m.kode} disahkan.`, 'Metrik gagal disahkan.');
    },
    onCabut: async (m) => {
      if (!(await tanya({
        judul: 'Cabut pengesahan',
        pesan: `Kembalikan ${m.kode} ke draf? Metrik draf tidak dipakai sebagai definisi resmi.`,
        teksYa: 'Cabut',
        ragam: 'warning',
      }))) return;
      await jalankan(() => api.cabutKatalogMetrik(m.id), `Pengesahan ${m.kode} dicabut.`, 'Pengesahan gagal dicabut.');
    },
    onHapus: async (m) => {
      if (!(await tanya({
        judul: 'Hapus metrik',
        pesan: `Hapus metrik ${m.kode}? Riwayat versinya tetap tersimpan.`,
        teksYa: 'Hapus',
      }))) return;
      await jalankan(() => api.hapusKatalogMetrik(m.id), `Metrik ${m.kode} dihapus.`, 'Metrik gagal dihapus.');
    },
  };

  const datasetTersimpan = (hasil) => {
    const baru = !formDataset?.awal;
    setFormDataset(null);
    if (baru) setPilihId(hasil.id);
    const turun = hasil.metrik_kembali_draf || 0;
    notify.success(baru
      ? `Dataset ${hasil.kode} dibuat.`
      : `Dataset ${hasil.kode} disimpan (v${hasil.versi}).${turun ? ` ${turun} metrik kembali ke draf.` : ''}`);
    segarkan();
  };

  const metrikTersimpan = (hasil) => {
    const baru = !formMetrik?.awal;
    setFormMetrik(null);
    notify.success(baru
      ? `Metrik ${hasil.kode} dibuat sebagai draf.`
      : `Metrik ${hasil.kode} disimpan (v${hasil.versi}).${hasil.kembali_draf ? ' Status kembali ke draf.' : ''}`);
    segarkan();
  };

  const detailAktif = detail && detail.id === pilihId ? detail : null;
  const galatDetail = galatDetailRaw?.id === pilihId ? galatDetailRaw.pesan : '';

  return (
    <div className="grid gap-4 lg:grid-cols-[18rem_minmax(0,1fr)]">
      <section className="self-start rounded-lg border border-hairline bg-surface">
        <header className="flex items-center justify-between gap-2 border-b border-hairline px-4 py-3">
          <h3 className="text-sm font-semibold text-ink">Dataset</h3>
          <button type="button" onClick={() => setFormDataset({ awal: null })} className={TOMBOL_UTAMA}>
            <Plus size={13} aria-hidden="true" /> Baru
          </button>
        </header>
        {galatDaftar && <div className="p-3"><ResourceError title="Dataset gagal dimuat" description={galatDaftar} onRetry={segarkan} /></div>}
        {!galatDaftar && daftar === null && (
          <KerangkaPanelDaftar label="Memuat dataset…" baris={4} />
        )}
        {daftar?.length === 0 && (
          <p className="px-4 py-6 text-xs leading-relaxed text-muted">
            Belum ada dataset untuk sumber ini. Mulai dari satu sumber yang sering ditanyakan,
            mis. penjualan unit dengan filter batal dan retur.
          </p>
        )}
        {daftar?.length > 0 && (
          <ul className="max-h-[60vh] overflow-y-auto py-1">
            {daftar.map((d) => (
              <li key={d.id}>
                <button type="button" onClick={() => setPilihId(d.id)} aria-current={d.id === pilihId ? 'true' : undefined}
                  className={`w-full px-4 py-2 text-left hover:bg-surface-soft focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-primary/40 ${d.id === pilihId ? 'bg-primary/5' : ''}`}>
                  <span className="block truncate text-sm font-medium text-ink">{d.nama}</span>
                  <span className="mt-0.5 flex items-center gap-2 text-[11px] text-muted">
                    <span className="truncate font-mono">{d.kode}</span>
                    <span className="ml-auto shrink-0 tabular-nums">{d.metrik_disahkan}/{d.jumlah_metrik} disahkan</span>
                  </span>
                </button>
              </li>
            ))}
          </ul>
        )}
      </section>

      <div className="min-w-0">
        {!pilihId && (
          <p className="rounded-lg border border-dashed border-hairline px-4 py-10 text-center text-xs text-muted">
            Pilih dataset untuk melihat definisi dan metriknya.
          </p>
        )}
        {pilihId && galatDetail && (
          <ResourceError title="Detail dataset gagal dimuat" description={galatDetail} onRetry={segarkan} />
        )}
        {pilihId && !galatDetail && !detailAktif && (
          <KerangkaPanelDaftar label="Memuat detail…" baris={5} kartu aksi={false} />
        )}
        {detailAktif && !galatDetail && (
          <DetailDataset
            detail={detailAktif}
            sibuk={sibuk}
            onUbah={() => setFormDataset({ awal: detailAktif })}
            onHapus={hapusDataset}
            onRiwayat={() => setRiwayat({ entitas: 'dataset', id: detailAktif.id, judul: detailAktif.kode })}
            onMetrikBaru={() => setFormMetrik({ awal: null })}
            aksiMetrik={aksiMetrik}
          />
        )}
      </div>

      <FormDataset open={Boolean(formDataset)} sumberId={sumberId} awal={formDataset?.awal}
        onTutup={() => setFormDataset(null)} onTersimpan={datasetTersimpan} />
      <FormMetrik open={Boolean(formMetrik)} dataset={detailAktif} awal={formMetrik?.awal}
        onTutup={() => setFormMetrik(null)} onTersimpan={metrikTersimpan} />
      <RiwayatVersi target={riwayat} onTutup={() => setRiwayat(null)} />
      {dialog}
    </div>
  );
}
