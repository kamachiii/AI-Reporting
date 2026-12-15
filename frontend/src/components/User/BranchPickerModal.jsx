import { useEffect, useMemo, useRef, useState } from 'react';
import { Check, Database, Search } from 'lucide-react';
import ModalFrame from '../Admin/common/ModalFrame';
import { kelompokCabangChat } from '../../utils/cabangChat';
import { saringPilihan } from '../../utils/pemilihData';
import { tombolSekunderKecil } from '../../utils/adminUi';
import TombolTutupModal from '../Admin/common/TombolTutupModal';

// Pemilih sumber data chat memakai pola yang sama dengan PemilihData di panel admin
// (kotak cari, kartu bernama + kode + engine, penghitung dan Tutup), supaya semua
// pilihan database, perusahaan, dan cabang terlihat dan bekerja seragam.
export default function BranchPickerModal({ open, onClose, kodeTersedia, cabangServer, aktif, onPilih }) {
  const [kata, setKata] = useState('');
  const inputRef = useRef(null);
  const grup = useMemo(() => kelompokCabangChat(kodeTersedia, cabangServer), [kodeTersedia, cabangServer]);
  const semua = useMemo(() => grup.flatMap((g) => g.cabang.map((c) => ({
    value: c.code, label: c.name || c.code, hint: c.name && c.name !== c.code ? c.code : '',
    keterangan: c.source_engine, perusahaan: g.company_name, mati: c.connected === false,
  }))), [grup]);
  const tampil = useMemo(() => saringPilihan(semua, kata), [semua, kata]);
  const tampilPerGrup = grup.map((g) => ({ nama: g.company_name, item: tampil.filter((i) => i.perusahaan === g.company_name) }))
    .filter((g) => g.item.length);

  useEffect(() => {
    if (!open) return undefined;
    const tunda = window.setTimeout(() => inputRef.current?.focus(), 60);
    return () => window.clearTimeout(tunda);
  }, [open]);

  // Kata cari dikosongkan saat menutup, supaya modal berikutnya dibuka dengan daftar lengkap.
  const tutup = () => { setKata(''); onClose(); };
  const pilih = (item) => { if (item.mati) return; onPilih(item.value); tutup(); };
  const padaEnter = (event) => {
    const pertama = tampil.find((i) => !i.mati);
    if (event.key === 'Enter' && pertama) { event.preventDefault(); pilih(pertama); }
  };

  return (
    <ModalFrame open={open} onClose={tutup} labelId="pemilih-sumber-data-judul" zClass="z-[70]">
      <div className="mx-auto flex max-h-[70vh] w-full max-w-2xl flex-col overflow-hidden rounded-xl border border-hairline bg-surface shadow-xl">
        <header className="relative border-b border-hairline py-3 pl-4 pr-14">
          <TombolTutupModal onClick={tutup} className="absolute right-2 top-1.5" />
          <h2 id="pemilih-sumber-data-judul" className="text-sm font-semibold text-ink">Pilih sumber data</h2>
          <p className="mt-0.5 text-xs text-muted">Pertanyaan berikutnya dijawab dari data cabang yang Anda pilih.</p>
        </header>

        <div className="border-b border-hairline px-4 py-2">
          <div className="relative">
            <Search size={14} className="pointer-events-none absolute left-2.5 top-1/2 -translate-y-1/2 text-muted" aria-hidden="true" />
            <input ref={inputRef} type="search" value={kata} onChange={(event) => setKata(event.target.value)} onKeyDown={padaEnter}
              placeholder="Cari nama atau kode cabang…" aria-label="Cari nama atau kode cabang"
              className="w-full rounded-md border border-hairline py-2 pl-8 pr-3 text-sm text-ink" />
          </div>
        </div>

        <div className="min-h-0 flex-1 space-y-4 overflow-y-auto p-4">
          {tampilPerGrup.map((g) => (
            <section key={g.nama || '-'} aria-label={g.nama || 'Cabang'}>
              {g.nama && grup.length > 0 && <h3 className="mb-2 text-xs font-medium text-muted">{g.nama}</h3>}
              <div role="listbox" aria-label={g.nama || 'Cabang'} className="grid grid-cols-2 gap-3 sm:grid-cols-3">
                {g.item.map((item) => {
                  const dipilih = item.value === aktif;
                  return (
                    <button key={item.value} type="button" role="option" aria-selected={dipilih} aria-disabled={item.mati || undefined}
                      onClick={() => pilih(item)} title={[item.label, item.hint, item.keterangan, item.mati ? 'belum terhubung' : ''].filter(Boolean).join(' · ')}
                      className={`relative flex min-h-[128px] w-full min-w-0 flex-col items-center justify-center gap-2 rounded-xl border p-3 text-center transition-all ${item.mati ? 'cursor-not-allowed border-hairline bg-surface opacity-55' : 'hover:border-primary hover:shadow-md'} ${dipilih ? 'border-primary bg-primary/5 ring-1 ring-primary/30' : 'border-hairline bg-surface'}`}>
                      {dipilih && (
                        <span className="absolute right-2 top-2 flex h-5 w-5 items-center justify-center rounded-full bg-primary text-on-primary">
                          <Check size={12} aria-hidden="true" />
                        </span>
                      )}
                      <span className="flex h-11 w-11 shrink-0 items-center justify-center rounded-full bg-surface-soft text-muted" aria-hidden="true"><Database size={20} /></span>
                      <span className="line-clamp-2 w-full break-words text-sm font-medium leading-snug text-ink">{item.label}</span>
                      {item.hint && <span className="w-full truncate font-mono text-[10px] text-muted">{item.hint}</span>}
                      <span className="-mt-1.5 w-full truncate text-[10px] font-medium text-body">{item.mati ? 'Belum terhubung' : item.keterangan}</span>
                    </button>
                  );
                })}
              </div>
            </section>
          ))}
          {!tampil.length && (
            <div className="py-10 text-center text-sm text-muted">
              {kata ? <>
                <span className="block">Tidak ada yang cocok dengan “{kata}”.</span>
                <button type="button" onClick={() => setKata('')} className="mt-2 rounded-md border border-hairline px-2.5 py-1 text-xs text-ink hover:bg-surface-soft">Tampilkan semua</button>
              </> : 'Belum ada cabang yang bisa dipilih.'}
            </div>
          )}
        </div>

        <footer className="flex items-center justify-between border-t border-hairline px-4 py-2.5">
          <span className="text-[11px] text-muted tabular-nums">
            {tampil.length === semua.length ? `${semua.length} cabang` : `${tampil.length} dari ${semua.length} cabang`}
          </span>
          <button type="button" onClick={tutup} className={tombolSekunderKecil}>Tutup</button>
        </footer>
      </div>
    </ModalFrame>
  );
}
