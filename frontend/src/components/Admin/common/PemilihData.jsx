import { useEffect, useMemo, useRef, useState } from 'react';
import { Check, ChevronDown, Search } from 'lucide-react';

import ModalFrame from './ModalFrame';
import { labelTerpilih, saringPilihan } from '../../../utils/pemilihData';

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
  lebarDaftar = 'max-w-lg',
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
        className={`inline-flex min-w-0 items-center gap-2 rounded-md border border-hairline bg-white px-2.5 py-2 text-left text-sm text-ink hover:bg-surface-soft disabled:cursor-not-allowed disabled:opacity-60 ${kelasTombol}`}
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
        panelClassName={lebarDaftar}
      >
        <div className="flex max-h-[70vh] w-full flex-col overflow-hidden rounded-xl border border-hairline bg-white shadow-xl">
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

          <ul role="listbox" aria-label={judul || label || 'Pilihan'} className="min-h-0 flex-1 overflow-y-auto px-2 py-2">
            {tampil.map((item) => {
              const aktif = String(item.value) === String(nilai);
              return (
                <li key={item.value}>
                  <button
                    type="button"
                    role="option"
                    aria-selected={aktif}
                    onClick={() => pilih(item)}
                    className={`flex w-full items-center gap-2 rounded-md px-2.5 py-2 text-left text-sm hover:bg-surface-soft ${aktif ? 'bg-primary/5 text-primary' : 'text-ink'}`}
                  >
                    <span className="min-w-0 flex-1">
                      <span className="block truncate">{item.label}</span>
                      {(item.hint || item.keterangan) && (
                        <span className="block truncate font-mono text-[11px] text-muted">
                          {[item.hint, item.keterangan].filter(Boolean).join(' · ')}
                        </span>
                      )}
                    </span>
                    {aktif && <Check size={14} className="shrink-0" aria-hidden="true" />}
                  </button>
                </li>
              );
            })}
            {!tampil.length && (
              <li className="px-3 py-6 text-center text-sm text-muted">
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
              </li>
            )}
          </ul>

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
