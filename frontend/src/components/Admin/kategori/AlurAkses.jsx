import { useState } from 'react';
import { Link } from 'react-router-dom';
import { ChevronDown, ChevronRight } from 'lucide-react';
import { formatAngka } from '../../../utils/kategoriIzin';

// Rantai akses data, ditampilkan agar admin baru melihat di mana halaman ini berada:
// tabel & view di database -> dikelompokkan jadi kategori -> kategori diberikan ke role -> pengguna memakai role.
// Simpul yang bukan halaman ini menjadi tautan hanya bila `tautan[id]` diberikan, karena tidak semua admin
// punya akses ke halaman lain. Panduan tertutup bawaan; pilihan admin diingat per halaman.
const SIMPUL = [
  { id: 'objek', judul: 'Katalog Data', ket: 'tabel & view database sumber' },
  { id: 'kategori', judul: 'Kategori', ket: 'kelompok tabel & view' },
  { id: 'role', judul: 'Role', ket: 'diberi akses per kategori' },
  { id: 'pengguna', judul: 'Pengguna', ket: 'memakai satu role' },
];

function bacaTerbuka(kunci) {
  try { return window.localStorage.getItem(kunci) === 'buka'; } catch { return false; }
}

function simpanTerbuka(kunci, terbuka) {
  try { window.localStorage.setItem(kunci, terbuka ? 'buka' : 'tutup'); } catch { /* penyimpanan tidak tersedia */ }
}

function Simpul({ simpul, aktif, angka, tujuan }) {
  const isi = (
    <>
      <span className="flex items-baseline justify-between gap-2">
        <span className={`text-sm font-medium ${aktif ? 'text-primary' : 'text-ink'}`}>{simpul.judul}</span>
        {angka != null && <span className="text-xs tabular-nums text-muted">{formatAngka(angka)}</span>}
      </span>
      <span className="mt-0.5 block text-xs text-muted">{aktif ? 'Anda di sini' : simpul.ket}</span>
    </>
  );
  const kelas = `block min-w-0 rounded-lg border px-3 py-2 ${aktif ? 'border-primary/40 bg-primary/5' : 'border-hairline bg-surface'}`;
  if (tujuan && !aktif) {
    return <Link to={tujuan} className={`${kelas} hover:border-primary/40 hover:bg-surface-soft focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary/40`}>{isi}</Link>;
  }
  return <div className={kelas} aria-current={aktif ? 'step' : undefined}>{isi}</div>;
}

export default function AlurAkses({ aktif, angka = {}, tautan = {}, kunciPanduan, judulPanduan = 'Cara memakai halaman ini', children }) {
  const kunci = `alur-akses:${kunciPanduan}`;
  const [terbuka, setTerbuka] = useState(() => bacaTerbuka(kunci));
  return (
    <section aria-label="Alur akses data" className="rounded-xl border border-hairline bg-surface px-4 py-3">
      <ol className="grid grid-cols-2 gap-2 sm:grid-cols-[1fr_auto_1fr_auto_1fr_auto_1fr] sm:items-center">
        {SIMPUL.flatMap((simpul, i) => [
          <li key={simpul.id} className="min-w-0">
            <Simpul simpul={simpul} aktif={aktif === simpul.id} angka={angka[simpul.id]} tujuan={tautan[simpul.id]} />
          </li>,
          i < SIMPUL.length - 1
            ? <li key={`${simpul.id}-panah`} aria-hidden="true" className="hidden text-muted sm:block"><ChevronRight size={16} /></li>
            : null,
        ])}
      </ol>
      {children && (
        <div className="mt-3 border-t border-hairline pt-2">
          <button
            type="button"
            aria-expanded={terbuka}
            onClick={() => { simpanTerbuka(kunci, !terbuka); setTerbuka(!terbuka); }}
            className="inline-flex items-center gap-1 rounded text-xs font-medium text-muted hover:text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary/40"
          >
            <ChevronDown size={14} className={`transition-transform ${terbuka ? '' : '-rotate-90'}`} aria-hidden="true" />
            {judulPanduan}
          </button>
          {terbuka && <div className="mt-2 text-sm text-body">{children}</div>}
        </div>
      )}
    </section>
  );
}
