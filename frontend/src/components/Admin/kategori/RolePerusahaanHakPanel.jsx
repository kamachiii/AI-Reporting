// Bagian tab Role perusahaan (dipindah apa adanya dari RolePerusahaanTab.jsx, review 4.4).
import { Loader2, MapPin, Save, Search, Settings2, ShieldCheck, X } from 'lucide-react';
import { formatAngka } from '../../../utils/kategoriIzin';
import PemilihData from '../common/PemilihData';
import { LABEL_BADGE } from './gayaKategori';

export default function RolePerusahaanHakPanel({ kartuRef, batasKartu, roleAktif, role, adminSistem, bukaSetelan, branch, cabang, pindahScope, setBranch, cabangKhusus, totalEfektif, cari, setCari, setHanyaDiberikan, hanyaDiberikan, dipilih, tampilKategori, datarKategori, hasilCari, pilihSemuaHasil, kosongkanHasil, galatGrant, muatGrant, company, daftarRef, memuatGrant, renderKategoriNode, kotor, setDipilih, awal, setDitolak, awalTolak, mintaSimpan, sibuk }) {
  return (
        <section ref={kartuRef} className="flex min-h-0 flex-col rounded-lg border border-hairline" style={batasKartu ? { maxHeight: batasKartu } : undefined}>
          <header className="flex flex-col gap-3 border-b border-hairline px-4 py-3">
            <div className="min-w-0">
              <h3 className="wrap-break-word text-sm font-semibold text-ink">Hak kategori · {roleAktif?.label || role || '—'}</h3>
              <div className="mt-0.5 flex flex-wrap items-center gap-1.5 text-xs text-muted">
                <span>Centang kategori untuk membuka datanya.</span>
                <details className="relative">
                  <summary
                    aria-label="Aturan hak kategori"
                    className="flex h-4 w-4 cursor-pointer list-none items-center justify-center rounded-full border border-hairline text-[10px] font-semibold text-muted hover:bg-surface-soft"
                  >
                    ?
                  </summary>
                  <div className="absolute right-0 z-30 mt-2 w-72 space-y-1.5 rounded-lg border border-hairline bg-surface p-3 text-[11px] leading-relaxed text-muted shadow-lg">
                    <p>Induk yang dicentang memberi seluruh sub-kategorinya.</p>
                    <p>Kategori membuka tabel beserta kolomnya, termasuk kolom sensitif.</p>
                    <p>Hak &quot;semua cabang&quot; berlaku di semua cabang; pencabutan per cabang selalu menang.</p>
                  </div>
                </details>
              </div>
            </div>
            <div className="flex flex-wrap items-center gap-2">
            {adminSistem && role && (
              <button
                type="button"
                onClick={bukaSetelan}
                title="Cakupan cabang pengguna dan kolom yang selalu ditutup"
                className="inline-flex items-center gap-1.5 rounded-md border border-hairline px-2.5 py-1.5 text-xs text-body hover:bg-surface-soft"
              >
                <Settings2 size={13} aria-hidden="true" /> Setelan role
              </button>
            )}
            <div className="flex items-center gap-2">
            <span className="text-xs text-muted">Cakupan</span>
            <PemilihData
              label="Cakupan"
              judul="Pilih cakupan hak kategori"
              nilai={branch}
              cadangan="Semua cabang"
              ikon={MapPin}
              pilihan={[
                { value: '', label: 'Semua cabang', keterangan: 'berlaku di semua cabang' },
                ...cabang.map((item) => ({ value: item.code, label: item.name, hint: item.code })),
              ]}
              onPilih={(nilai) => pindahScope(() => setBranch(nilai))}
              cariPlaceholder="Cari nama atau kode cabang"
              kelasTombol="text-xs"
            />
            </div>
            </div>
          </header>

          {(branch || cabangKhusus.length > 0) && (
          <div className="flex flex-wrap items-center gap-2 border-b border-hairline bg-surface-soft/60 px-4 py-2 text-[11px] text-muted">
            <ShieldCheck size={13} />
            {branch && (
              <span>
                Hak cabang {branch} menimpa hak semua cabang. Tombol cabut menutup kategori di cabang ini.
              </span>
            )}
            {branch && <span className={`${LABEL_BADGE} border-hairline bg-surface text-muted`}>efektif di cabang ini {formatAngka(totalEfektif)} kategori</span>}
            {!branch && cabangKhusus.length > 0 && (
              <span className={`${LABEL_BADGE} border-warning/40 bg-surface text-warning`} title="Cabang berikut tetap mendapat tambahan haknya sendiri">
                {cabangKhusus.length} cabang punya tambahan
              </span>
            )}
          </div>
          )}

          {/* Penyaring tampilan. Katalognya ratusan baris dan satu kategori
              bisa berisi 110 sub, jadi memeriksa satu role tidak lagi berarti
              menggulir seluruh katalog. */}
          <div className="flex flex-wrap items-center gap-2 border-b border-hairline bg-surface px-4 py-2">
            <div className="relative min-w-48 flex-1">
              <Search size={13} className="pointer-events-none absolute left-2.5 top-1/2 -translate-y-1/2 text-muted" aria-hidden="true" />
              <input
                type="search"
                value={cari}
                onChange={(e) => setCari(e.target.value)}
                placeholder="Cari nama atau kode kategori"
                aria-label="Cari kategori"
                className="w-full rounded-md border border-hairline py-1.5 pl-8 pr-8 text-xs text-ink"
              />
              {cari && (
                <button
                  type="button"
                  onClick={() => setCari('')}
                  aria-label="Kosongkan pencarian"
                  className="absolute right-1.5 top-1/2 -translate-y-1/2 rounded p-1 text-muted hover:bg-surface-soft"
                >
                  <X size={12} />
                </button>
              )}
            </div>
            <button
              type="button"
              onClick={() => setHanyaDiberikan((sekarang) => !sekarang)}
              aria-pressed={hanyaDiberikan}
              title="Tampilkan hanya baris yang berlaku untuk role ini"
              className={`inline-flex items-center gap-1.5 rounded-md border px-2.5 py-1.5 text-xs ${hanyaDiberikan ? 'border-primary/40 bg-primary/5 text-primary' : 'border-hairline text-muted hover:bg-surface-soft'}`}
            >
              Hanya yang diberikan
              <span className="tabular-nums">{formatAngka(dipilih.size)}</span>
            </button>
            {(cari || hanyaDiberikan) && (
              <span className="text-[11px] text-muted">
                {formatAngka(tampilKategori.length)} dari {formatAngka(datarKategori.length)} baris
              </span>
            )}
            {hasilCari.length > 0 && (
              <div className="flex items-center gap-1.5">
                <button
                  type="button"
                  onClick={pilihSemuaHasil}
                  title={`Beri ${formatAngka(hasilCari.length)} kategori yang cocok beserta turunannya`}
                  className="rounded-md border border-primary/40 bg-primary/5 px-2.5 py-1.5 text-xs font-medium text-primary hover:bg-primary/10"
                >
                  Pilih semua hasil
                </button>
                <button
                  type="button"
                  onClick={kosongkanHasil}
                  title={`Lepas ${formatAngka(hasilCari.length)} kategori yang cocok beserta turunannya`}
                  className="rounded-md border border-hairline px-2.5 py-1.5 text-xs text-muted hover:bg-surface-soft"
                >
                  Kosongkan hasil
                </button>
              </div>
            )}
          </div>

          {galatGrant && (
            <div className="mx-4 mt-3 flex flex-wrap items-center justify-between gap-2 rounded-md border border-error/30 bg-error/5 px-3 py-2 text-xs text-error">
              <span>{galatGrant}</span>
              <button type="button" onClick={() => muatGrant(company, role)} className="rounded border border-error/30 px-2 py-1 hover:bg-surface">Coba lagi</button>
            </div>
          )}

          <div
            ref={daftarRef}
            className={`min-h-0 flex-1 overflow-y-auto overscroll-contain px-4 py-2 transition-opacity ${memuatGrant ? 'opacity-60' : ''}`}
          >
            {memuatGrant && <p className="flex items-center gap-2 py-2 text-xs text-muted"><Loader2 size={13} className="animate-spin" /> Memuat hak kategori…</p>}
            {tampilKategori.map(renderKategoriNode)}
            {tampilKategori.length === 0 && datarKategori.length > 0 && (
              <p className="py-4 text-xs text-muted">
                Tidak ada baris yang cocok dengan saringan. Kosongkan pencarian atau matikan
                “Hanya yang diberikan”.
              </p>
            )}
            {datarKategori.length === 0 && <p className="py-6 text-center text-sm text-muted">Katalog kategori masih kosong. Hubungi admin sistem.</p>}
          </div>

          <footer className="flex flex-wrap items-center justify-between gap-2 border-t border-hairline px-4 py-3">
            <span className="flex flex-wrap items-center gap-2 text-xs text-muted">
              <ShieldCheck size={13} />
              <span>{memuatGrant
                ? 'memuat hak kategori…'
                : `${formatAngka(totalEfektif)} kategori`}
                {!memuatGrant && ` · ${branch ? `cabang ${branch}` : 'semua cabang'}`}</span>
              {kotor && <span className={`${LABEL_BADGE} border-warning/40 bg-warning/5 text-warning`}>belum disimpan</span>}
            </span>
            <div className="flex items-center gap-2">
              {kotor && (
                <button type="button" onClick={() => { setDipilih(new Set(awal)); setDitolak(new Set(awalTolak)); }} className="rounded-md border border-hairline px-3 py-2 text-xs hover:bg-surface-soft">Batalkan perubahan</button>
              )}
              <button type="button" onClick={mintaSimpan} disabled={sibuk || !role || !kotor} className={`inline-flex items-center gap-2 rounded-md px-3 py-2 text-xs font-semibold ${sibuk || !role || !kotor ? 'cursor-not-allowed border border-hairline bg-surface-soft text-muted' : 'bg-primary text-on-primary hover:bg-primary/90'}`}>
                <Save size={13} /> Simpan hak kategori
              </button>
            </div>
          </footer>
        </section>
  );
}
