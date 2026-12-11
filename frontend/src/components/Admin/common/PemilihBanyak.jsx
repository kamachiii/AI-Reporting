import { useEffect, useMemo, useRef, useState } from 'react';
import { Check, ChevronDown, Search, X } from 'lucide-react';

import ModalFrame from './ModalFrame';
import { saringPilihan, inisial } from '../../../utils/pemilihData';
import { tombolUtamaKecil } from '../../../utils/adminUi';

// Pemilih banyak pilihan yang dibuka sebagai modal. Pasangan PemilihData
// (pilih satu). Daftar yang dicentang disimpan sebagai draf dan baru berlaku
// setelah "Terapkan", jadi menutup modal tidak mengubah tampilan di belakangnya.
//
// Kosong berarti "semua": tidak ada daftar panjang yang harus dicentang satu
// per satu hanya untuk melihat seluruh cakupan.
export default function PemilihBanyak({
  label,
  judul,
  satuan = 'pilihan',
  nilai = [],
  pilihan = [],
  onTerapkan,
  ikon: Ikon,
  cadangan = 'Semua',
  cariPlaceholder = 'Cari…',
  kosong = 'Belum ada pilihan.',
  disabled = false,
  kelasTombol = '',
}) {
  const [terbuka, setTerbuka] = useState(false);
  const [kata, setKata] = useState('');
  const [draf, setDraf] = useState(() => new Set(nilai));
  const inputRef = useRef(null);

  const tampil = useMemo(() => saringPilihan(pilihan, kata), [pilihan, kata]);
  const peta = useMemo(() => new Map(pilihan.map((item) => [String(item.value), item])), [pilihan]);

  useEffect(() => {
    if (!terbuka) return undefined;
    const tunda = window.setTimeout(() => inputRef.current?.focus(), 60);
    return () => window.clearTimeout(tunda);
  }, [terbuka]);

  const buka = () => {
    setDraf(new Set(nilai.map(String)));
    setKata('');
    setTerbuka(true);
  };

  const ubah = (value) => setDraf((sekarang) => {
    const baru = new Set(sekarang);
    const kunci = String(value);
    if (baru.has(kunci)) baru.delete(kunci); else baru.add(kunci);
    return baru;
  });

  const tambahHasil = () => setDraf((sekarang) => new Set([
    ...sekarang, ...tampil.map((item) => String(item.value)),
  ]));

  const terapkan = () => {
    // Urutan mengikuti daftar sumber supaya hasilnya stabil, bukan urutan klik.
    onTerapkan?.(pilihan.map((item) => String(item.value)).filter((value) => draf.has(value)));
    setTerbuka(false);
  };

  const jumlah = nilai.length;
  const teksTombol = jumlah === 0
    ? cadangan
    : jumlah === 1
      ? (peta.get(String(nilai[0]))?.label || String(nilai[0]))
      : `${jumlah} ${satuan} dipilih`;
  const terpilihDraf = [...draf].map((value) => peta.get(value) || { value, label: value });

  return (
    <>
      <button
        type="button"
        onClick={buka}
        disabled={disabled}
        aria-haspopup="dialog"
        aria-label={`${label}: ${teksTombol}`}
        title={`${label}: ${teksTombol}`}
        className={`inline-flex h-9 min-w-0 items-center gap-2 rounded-lg border bg-surface px-3 text-left text-xs font-medium text-ink transition-colors hover:bg-surface-soft focus-visible:ring-2 focus-visible:ring-primary/40 disabled:cursor-not-allowed disabled:opacity-60 ${jumlah ? 'border-primary/30 bg-primary/5 text-primary-active' : 'border-hairline'} ${kelasTombol}`}
      >
        {Ikon && <Ikon size={14} className="shrink-0 text-primary" aria-hidden="true" />}
        <span className="min-w-0 flex-1 truncate">{teksTombol}</span>
        {jumlah > 1 && <span className="shrink-0 rounded bg-primary/10 px-1.5 py-0.5 font-mono text-[10px] tabular-nums text-primary-active">{jumlah}</span>}
        <ChevronDown size={12} className="shrink-0 text-muted" aria-hidden="true" />
      </button>

      <ModalFrame open={terbuka} onClose={() => setTerbuka(false)} labelId={`pemilih-banyak-${label}`} zClass="z-[70]">
        <div className="mx-auto flex max-h-[80vh] w-full max-w-3xl flex-col overflow-hidden rounded-xl border border-hairline bg-surface shadow-xl">
          <header className="flex items-start justify-between gap-3 border-b border-hairline px-4 py-3">
            <div className="min-w-0">
              <h2 id={`pemilih-banyak-${label}`} className="truncate text-sm font-semibold text-ink">{judul || label}</h2>
              <p className="mt-0.5 text-xs text-muted">Centang satu atau lebih. Tanpa centang berarti semua {satuan}.</p>
            </div>
            <button type="button" onClick={() => setTerbuka(false)} aria-label="Tutup" className="rounded p-1.5 text-muted hover:bg-surface-soft focus-visible:ring-2 focus-visible:ring-primary/40">
              <X size={15} aria-hidden="true" />
            </button>
          </header>

          <div className="flex flex-wrap items-center gap-2 border-b border-hairline px-4 py-2">
            <div className="relative min-w-48 flex-1">
              <Search size={14} className="pointer-events-none absolute left-2.5 top-1/2 -translate-y-1/2 text-muted" aria-hidden="true" />
              <input
                ref={inputRef}
                type="search"
                value={kata}
                onChange={(event) => setKata(event.target.value)}
                placeholder={cariPlaceholder}
                aria-label={cariPlaceholder}
                className="w-full rounded-md border border-hairline py-2 pl-8 pr-3 text-sm text-ink"
              />
            </div>
            <button type="button" onClick={tambahHasil} disabled={!tampil.length} className="rounded-md border border-hairline px-2.5 py-2 text-xs text-ink hover:bg-surface-soft disabled:opacity-40">
              {kata ? 'Pilih hasil pencarian' : 'Pilih semua'}
            </button>
            <button type="button" onClick={() => setDraf(new Set())} disabled={!draf.size} className="rounded-md border border-hairline px-2.5 py-2 text-xs text-muted hover:bg-surface-soft disabled:opacity-40">
              Kosongkan
            </button>
          </div>

          <div className="min-h-0 flex-1 overflow-y-auto p-4">
            {tampil.length > 0 && (
              <div role="group" aria-label={judul || label} className="grid grid-cols-1 gap-2.5 sm:grid-cols-2 md:grid-cols-3">
                {tampil.map((item) => {
                  const aktif = draf.has(String(item.value));
                  return (
                    <button
                      key={item.value}
                      type="button"
                      role="checkbox"
                      aria-checked={aktif}
                      onClick={() => ubah(item.value)}
                      className={`flex min-w-0 items-start gap-3 rounded-lg border p-3 text-left transition-colors focus-visible:ring-2 focus-visible:ring-primary/40 ${aktif ? 'border-primary/50 bg-primary/5' : 'border-hairline bg-surface hover:border-primary/30'}`}
                    >
                      <span aria-hidden="true" className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-surface-soft text-xs font-bold text-muted">
                        {Ikon ? <Ikon size={16} /> : inisial(item)}
                      </span>
                      <span className="min-w-0 flex-1">
                        <span className="block wrap-break-word text-sm font-medium leading-snug text-ink">{item.label}</span>
                        {(item.hint || item.keterangan) && (
                          <span className="mt-0.5 block truncate font-mono text-[10px] text-muted">
                            {[item.hint, item.keterangan].filter(Boolean).join(' · ')}
                          </span>
                        )}
                      </span>
                      <span aria-hidden="true" className={`flex h-5 w-5 shrink-0 items-center justify-center rounded-md border ${aktif ? 'border-primary bg-primary text-on-primary' : 'border-hairline bg-surface'}`}>
                        {aktif && <Check size={13} />}
                      </span>
                    </button>
                  );
                })}
              </div>
            )}
            {!tampil.length && (
              <div className="py-10 text-center text-sm text-muted">
                {kata ? `Tidak ada yang cocok dengan “${kata}”.` : kosong}
              </div>
            )}
          </div>

          <footer className="flex flex-wrap items-center justify-between gap-3 border-t border-hairline px-4 py-3">
            <p className="text-xs text-muted tabular-nums" aria-live="polite">
              {draf.size
                ? `${draf.size} ${satuan} dipilih${terpilihDraf.length === 1 ? ` · ${terpilihDraf[0].label}` : ''}`
                : `Semua ${satuan} (${pilihan.length})`}
            </p>
            <div className="flex gap-2">
              <button type="button" onClick={() => setTerbuka(false)} className="rounded-md border border-hairline px-3 py-2 text-xs hover:bg-surface-soft">Batal</button>
              <button type="button" onClick={terapkan} className={`${tombolUtamaKecil}`}>Terapkan</button>
            </div>
          </footer>
        </div>
      </ModalFrame>
    </>
  );
}
