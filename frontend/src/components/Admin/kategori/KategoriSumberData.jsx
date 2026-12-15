import { Check, Database, Eye } from 'lucide-react';
import { formatAngka } from '../../../utils/kategoriIzin';
import { ringkasSumber, tahapSumber } from '../../../utils/sumberKategori';
import { tombolSekunderKecil, tombolUtamaKecil } from '../../../utils/adminUi';

// Migrasi satu sumber berjalan berurutan: petakan objek -> tinjau dampak -> aktifkan.
const LANGKAH = ['Petakan', 'Tinjau dampak', 'Aktifkan'];
const LANGKAH_SELESAI = { katalog: 0, petakan: 0, aktifkan: 1, aktif: 3 };

const LENCANA = {
  katalog: ['border-warning/40 bg-warning/5 text-warning', 'Struktur belum dibaca'],
  petakan: ['border-warning/40 bg-warning/5 text-warning', 'Perlu dipetakan'],
  aktifkan: ['border-primary/30 bg-primary/5 text-primary', 'Siap diaktifkan'],
  aktif: ['border-success/30 bg-success/5 text-success', 'Aturan kategori aktif'],
};

function Langkah({ tahap }) {
  const selesai = LANGKAH_SELESAI[tahap];
  return (
    <ol className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs" aria-label="Tahap migrasi sumber ini">
      {LANGKAH.map((nama, i) => {
        const sudah = i < selesai;
        const sekarang = i === selesai && tahap !== 'katalog';
        return (
          <li key={nama} className={`flex items-center gap-1.5 ${sudah ? 'text-success' : sekarang ? 'font-medium text-ink' : 'text-muted'}`} aria-current={sekarang ? 'step' : undefined}>
            <span className={`flex h-4 w-4 items-center justify-center rounded-full border text-[10px] ${sudah ? 'border-success/40 bg-success/10' : sekarang ? 'border-primary bg-primary/10 text-primary' : 'border-hairline'}`}>
              {sudah ? <Check size={10} aria-hidden="true" /> : i + 1}
            </span>
            {nama}
          </li>
        );
      })}
    </ol>
  );
}

function BarisSumber({ item, bukaPemetaan, sibuk, kembalikanKeLama, mintaAktivasi }) {
  const t = tahapSumber(item);
  const [kelasLencana, teksLencana] = LENCANA[t.tahap];
  return (
    <li className="space-y-2 px-4 py-3">
      <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
        <Database size={16} className="shrink-0 text-muted" aria-hidden="true" />
        <div className="min-w-0 flex-1 basis-56">
          <p className="truncate text-sm font-medium text-ink">{item.name}</p>
          <p className="truncate text-xs text-muted">{item.db_engine} · {item.db_name}</p>
        </div>
        <div className="w-full basis-52 sm:w-auto sm:max-w-60 sm:flex-1">
          <div className="h-1.5 overflow-hidden rounded-full bg-surface-soft" role="progressbar" aria-valuemin={0} aria-valuemax={100} aria-valuenow={t.persen} aria-label={`Objek berkategori di ${item.name}`}>
            <div className={`h-full rounded-full ${t.tuntas ? 'bg-success' : 'bg-warning'}`} style={{ width: `${t.persen}%` }} />
          </div>
          <p className="mt-1 text-xs tabular-nums text-muted">
            {t.total > 0 ? `${formatAngka(t.dipetakan)} dari ${formatAngka(t.total)} objek sudah punya kategori` : 'Belum ada objek terdata'}
          </p>
        </div>
        <span className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[11px] font-medium ${kelasLencana}`}>{teksLencana}</span>
        <div className="flex flex-wrap items-center gap-2">
          {t.tahap === 'katalog' && <span className="text-xs text-muted">Struktur tabel sumber ini belum dibaca, jadi belum ada objek untuk dipetakan.</span>}
          {t.tahap === 'petakan' && (
            <button type="button" onClick={() => bukaPemetaan(item)} className={tombolUtamaKecil}>Petakan {formatAngka(t.belum)} objek</button>
          )}
          {t.tahap === 'aktifkan' && (
            <button type="button" disabled={sibuk} onClick={() => mintaAktivasi(item)} className={tombolUtamaKecil}>Tinjau dampak & aktifkan</button>
          )}
          {t.tahap !== 'katalog' && (
            <button type="button" onClick={() => bukaPemetaan(item)} className={tombolSekunderKecil}><Eye size={13} aria-hidden="true" /> Lihat objek</button>
          )}
          {t.tahap === 'aktif' && (
            <button type="button" disabled={sibuk} onClick={() => kembalikanKeLama(item)} className="rounded-md px-2 py-2 text-xs text-muted hover:bg-error/5 hover:text-error disabled:opacity-50">Kembali ke aturan lama</button>
          )}
        </div>
      </div>
      {t.tahap !== 'aktif' && <div className="pl-8"><Langkah tahap={t.tahap} /></div>}
    </li>
  );
}

export default function KategoriSumberData({ sumber, bukaPemetaan, sibuk, kembalikanKeLama, mintaAktivasi }) {
  const hitung = ringkasSumber(sumber);
  const semuaAktif = sumber.length > 0 && hitung.aktif === sumber.length;
  const perluTindakan = sumber.length - hitung.aktif;
  return (
    <section className="rounded-xl border border-hairline bg-surface">
      <header className="px-4 py-3">
        <h3 className="font-serif text-lg text-ink">Sumber data</h3>
        <p className="mt-1 max-w-3xl text-sm text-muted">
          Sebuah database baru memakai kategori setelah semua tabel dan view-nya punya kategori. Selama belum aktif,
          akses ke sumber itu masih mengikuti aturan role yang lama. Sesudah aktif, objek tanpa kategori otomatis
          tertutup untuk semua role.
        </p>
        <p className={`mt-2 text-sm font-medium ${semuaAktif ? 'text-success' : 'text-ink'}`}>
          {sumber.length === 0 && 'Belum ada sumber data terdaftar.'}
          {semuaAktif && `Semua ${sumber.length} sumber sudah memakai aturan kategori.`}
          {sumber.length > 0 && !semuaAktif && `${perluTindakan} dari ${sumber.length} sumber masih perlu tindakan.`}
        </p>
      </header>
      {sumber.length > 0 && (
        <ul className="divide-y divide-hairline border-t border-hairline">
          {sumber.map((item) => (
            <BarisSumber key={item.id} item={item} bukaPemetaan={bukaPemetaan} sibuk={sibuk} kembalikanKeLama={kembalikanKeLama} mintaAktivasi={mintaAktivasi} />
          ))}
        </ul>
      )}
    </section>
  );
}
