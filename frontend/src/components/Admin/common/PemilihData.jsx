import { useEffect, useMemo, useRef, useState } from 'react';
import { Check, ChevronDown, Search } from 'lucide-react';

import ModalFrame from './ModalFrame';
import { labelTerpilih, saringPilihan, inisial } from '../../../utils/pemilihData';

// Pemilih daftar data (perusahaan, cabang, model AI) yang dibuka sebagai modal
// dengan kotak cari.
//
// Kenapa bukan <select>: daftar perusahaan/cabang/model bisa panjang, dan
// <select> native tidak bisa dicari, tidak menampilkan kode di samping nama,
// dan pada Windows daftarnya menutupi layar tanpa kotak pencarian. Satu baris
// daftar di sini bisa memuat nama + kode, dan pencarian mencocokkan keduanya.
export default function PemilihData({
  label,
  judul,
  nilai,
  pilihan = [],
  onPilih,
  cariPlaceholder = 'Cari…',
  kosong = 'Belum ada pilihan.',
  cadangan = 'Pilih…',
  ikon: Ikon,
  disabled = false,
  title,
  kelasTombol = '',
  lebarDaftar = 'max-w-2xl',
  autoFokus = true,
}) {
  const [terbuka, setTerbuka] = useState(false);
  const [kata, setKata] = useState('');
  const inputRef = useRef(null);

  const terpilih = useMemo(
    () => labelTerpilih(pilihan, nilai, cadangan), [pilihan, nilai, cadangan]);
  const tampil = useMemo(() => saringPilihan(pilihan, kata), [pilihan, kata]);

  useEffect(() => {
    if (!terbuka) return undefined;
    const tunda = window.setTimeout(() => {
      if (autoFokus) inputRef.current?.focus();
    }, 60);
    return () => window.clearTimeout(tunda);
  }, [terbuka, autoFokus]);

  const pilih = (item) => {
    onPilih?.(item.value, item);
    setTerbuka(false);
  };

  const padaTombolCari = (event) => {
    if (event.key === 'Enter' && tampil.length) {
      event.preventDefault();
      pilih(tampil[0]);
    }
  };

  return (
    <>
      <button
        type="button"
        onClick={() => { setKata(''); setTerbuka(true); }}
        disabled={disabled}
        title={title}
        aria-haspopup="dialog"
        aria-label={label ? `${label}: ${terpilih}` : undefined}
        className={`inline-flex min-w-0 items-center gap-2 rounded-md border border-hairline bg-surface px-2.5 py-2 text-left text-sm text-ink hover:bg-surface-soft disabled:cursor-not-allowed disabled:opacity-60 ${kelasTombol}`}
      >
        {Ikon && <Ikon size={14} className="shrink-0 text-muted" aria-hidden="true" />}
        <span className="min-w-0 flex-1 truncate">{terpilih}</span>
        <ChevronDown size={14} className="shrink-0 text-muted" aria-hidden="true" />
      </button>

      <ModalFrame
        open={terbuka}
        onClose={() => setTerbuka(false)}
        labelId="pemilih-data-judul"
        zClass="z-[70]"
      >
        {/* Lebar panel dipasang di kartu dalam, bukan lewat panelClassName:
            ModalFrame membawa `max-w-full` bawaan yang menang atas `max-w-*`
            dari pemanggil, sehingga batas lebar di sana tidak pernah berlaku. */}
        <div className={`mx-auto flex max-h-[70vh] w-full flex-col overflow-hidden rounded-xl border border-hairline bg-surface shadow-xl ${lebarDaftar}`}>
          <header className="flex flex-wrap items-center gap-2 border-b border-hairline px-4 py-3">
            <h2 id="pemilih-data-judul" className="min-w-0 flex-1 truncate text-sm font-semibold text-ink">
              {judul || label || 'Pilih'}
            </h2>
          </header>

          <div className="border-b border-hairline px-4 py-2">
            <div className="relative">
              <Search size={14} className="pointer-events-none absolute left-2.5 top-1/2 -translate-y-1/2 text-muted" aria-hidden="true" />
              <input
                ref={inputRef}
                type="search"
                value={kata}
                onChange={(event) => setKata(event.target.value)}
                onKeyDown={padaTombolCari}
                placeholder={cariPlaceholder}
                aria-label={cariPlaceholder}
                className="w-full rounded-md border border-hairline py-2 pl-8 pr-3 text-sm text-ink"
              />
            </div>
          </div>

          <div className="min-h-0 flex-1 overflow-y-auto p-4">
            {tampil.length > 0 && (
              <div role="listbox" aria-label={judul || label || 'Pilihan'} className="grid grid-cols-2 gap-3 sm:grid-cols-3">
                {tampil.map((item) => {
                  const aktif = String(item.value) === String(nilai);
                  return (
                    <button
                      key={item.value}
                      type="button"
                      role="option"
                      aria-selected={aktif}
                      onClick={() => pilih(item)}
                      title={[item.label, item.hint, item.keterangan].filter(Boolean).join(' · ')}
                      className={`relative flex min-h-[128px] w-full min-w-0 flex-col items-center justify-center gap-2 rounded-xl border p-3 text-center transition-all hover:border-primary hover:shadow-md ${aktif ? 'border-primary bg-primary/5 ring-1 ring-primary/30' : 'border-hairline bg-surface'}`}
                    >
                      {aktif && (
                        <span className="absolute right-2 top-2 flex h-5 w-5 items-center justify-center rounded-full bg-primary text-on-primary">
                          <Check size={12} aria-hidden="true" />
                        </span>
                      )}
                      <span className="flex h-11 w-11 shrink-0 items-center justify-center rounded-full bg-surface-soft text-muted" aria-hidden="true">
                        {Ikon ? <Ikon size={20} /> : (
                          <span className="text-xs font-bold">{inisial(item)}</span>
                        )}
                      </span>
                      <span className="line-clamp-2 w-full break-words text-sm font-medium leading-snug text-ink">
                        {item.label}
                      </span>
                      {/* Dua baris terpisah: keterangan (mis. engine) tetap terbaca
                          walau hint (mis. nama database) panjang dan terpotong. */}
                      {item.hint && (
                        <span className="w-full truncate font-mono text-[10px] text-muted">{item.hint}</span>
                      )}
                      {item.keterangan && (
                        <span className="-mt-1.5 w-full truncate text-[10px] font-medium text-body">{item.keterangan}</span>
                      )}
                    </button>
                  );
                })}
              </div>
            )}
            {!tampil.length && (
              <div className="py-10 text-center text-sm text-muted">
                {kata ? (
                  <>
                    <span className="block">Tidak ada yang cocok dengan “{kata}”.</span>
                    <button
                      type="button"
                      onClick={() => setKata('')}
                      className="mt-2 rounded-md border border-hairline px-2.5 py-1 text-xs text-ink hover:bg-surface-soft"
                    >
                      Tampilkan semua
                    </button>
                  </>
                ) : kosong}
              </div>
            )}
          </div>

          <footer className="flex items-center justify-between border-t border-hairline px-4 py-2.5">
            <span className="text-[11px] text-muted tabular-nums">
              {tampil.length === pilihan.length
                ? `${pilihan.length} pilihan`
                : `${tampil.length} dari ${pilihan.length} pilihan`}
            </span>
            <button
              type="button"
              onClick={() => setTerbuka(false)}
              className="rounded-md border border-hairline px-3 py-1.5 text-xs hover:bg-surface-soft"
            >
              Tutup
            </button>
          </footer>
        </div>
      </ModalFrame>
    </>
  );
}
