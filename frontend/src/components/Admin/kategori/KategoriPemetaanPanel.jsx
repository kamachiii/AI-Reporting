// Bagian tab Kategori (dipindah apa adanya dari KategoriTab.jsx, review 4.4).
import { Filter, Loader2, Search, Undo2, X } from 'lucide-react';
import { formatAngka } from '../../../utils/kategoriIzin';
import { LABEL_BADGE } from './gayaKategori';
import { tombolSekunderKecil, tombolUtamaKecil } from '../../../utils/adminUi';

export default function KategoriPemetaanPanel({ panelRef, sumberAktif, sumber, gantiSumber, tutupPemetaan, setSubTab, setKategoriFilter, subTab, kategoriFilter, cari, setCari, tipe, setTipe, hanyaBelum, setHanyaBelum, pilihSemuaFilter, memilihSemua, katalog, memuatPanel, galatPanel, setVersi, semuaHalamanDipilih, setDipilih, barisKatalog, kunciObjek, dipilih, cariDebounce, barisTerpetakan, sibuk, lepas, undoLepas, urungkanLepas, setUndoLepas, tujuan, setTujuan, datar, petakan, terpetakan, offset, setOffset, totalHalaman }) {
  return (
        <section ref={panelRef} className="rounded-xl border border-hairline bg-surface">
          <header className="flex flex-wrap items-center gap-3 border-b border-hairline px-4 py-3">
            <div className="min-w-0 flex-1">
              <h3 id="judul-detail-sumber" className="text-sm font-semibold text-ink">Objek di sumber data</h3>
              <p className="text-xs text-muted">Objek adalah tabel atau view. Centang objek, pilih kategorinya, lalu petakan. Satu objek boleh masuk ke lebih dari satu kategori.</p>
            </div>
            <label className="flex items-center gap-2 text-xs text-muted">
              Sumber
              <select value={sumberAktif.id} onChange={(e) => gantiSumber(e.target.value)} aria-label="Sumber data yang dilihat" className="max-w-52 rounded-md border border-hairline bg-surface px-2.5 py-1.5 text-xs text-ink">
                {sumber.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
              </select>
            </label>
            <div className="flex rounded-md border border-hairline p-0.5 text-xs">
              <button type="button" onClick={() => { setSubTab('katalog'); setKategoriFilter(null); }} className={`rounded px-3 py-1.5 ${subTab === 'katalog' ? 'bg-primary/10 text-primary' : 'text-muted'}`}>Semua objek</button>
              <button type="button" onClick={() => setSubTab('terpetakan')} className={`rounded px-3 py-1.5 ${subTab === 'terpetakan' ? 'bg-primary/10 text-primary' : 'text-muted'}`}>Sudah berkategori</button>
            </div>
            <button type="button" onClick={tutupPemetaan} className="rounded p-1.5 text-muted hover:bg-surface-soft" aria-label="Tutup detail sumber"><X size={15} /></button>
          </header>

          {kategoriFilter && (
            <div className="flex flex-wrap items-center gap-2 border-b border-hairline bg-primary/5 px-4 py-2 text-xs text-primary">
              <Filter size={13} />
              <span>Objek di kategori <span className="font-medium">{kategoriFilter.nama}</span> (termasuk sub-kategori)</span>
              <button type="button" onClick={() => setKategoriFilter(null)} className="ml-auto inline-flex items-center gap-1 rounded border border-primary/30 px-2 py-0.5 hover:bg-surface">Hapus filter <X size={12} /></button>
            </div>
          )}

          <div className="flex flex-wrap items-center gap-2 border-b border-hairline px-4 py-3">
            <label className="flex min-w-55 flex-1 items-center gap-2 rounded-md border border-hairline px-2.5 py-2">
              <Search size={14} className="text-muted" aria-hidden="true" />
              <input value={cari} onChange={(e) => setCari(e.target.value)} placeholder="Cari nama tabel/kolom" aria-label="Cari objek" className="w-full bg-transparent text-sm outline-none" />
              {cari && <button type="button" onClick={() => setCari('')} aria-label="Bersihkan pencarian objek" className="text-muted hover:text-ink"><X size={14} /></button>}
            </label>
            {subTab === 'katalog' && (
              <>
                <select value={tipe} onChange={(e) => setTipe(e.target.value)} aria-label="Filter tipe objek" className="rounded-md border border-hairline px-2.5 py-2 text-xs">
                  <option value="">Semua tipe</option>
                  <option value="tabel">Tabel</option>
                  <option value="view">View</option>
                </select>
                <label className="flex items-center gap-2 text-xs text-muted"><input type="checkbox" checked={hanyaBelum} onChange={(e) => setHanyaBelum(e.target.checked)} /> Hanya yang belum punya kategori</label>
                <button type="button" onClick={pilihSemuaFilter} disabled={memilihSemua || !(katalog?.total)} className="inline-flex items-center gap-1.5 rounded-md border border-hairline px-2.5 py-1.5 text-xs hover:bg-surface-soft disabled:opacity-50">
                  {memilihSemua ? <Loader2 size={13} className="animate-spin" /> : null} Pilih semua {formatAngka(katalog?.total ?? 0)}
                </button>
              </>
            )}
            {memuatPanel && <span className="inline-flex items-center gap-1 text-xs text-muted"><Loader2 size={13} className="animate-spin" /> memuat…</span>}
          </div>

          {galatPanel && (
            <div className="mx-4 mt-3 flex flex-wrap items-center justify-between gap-2 rounded-md border border-error/30 bg-error/5 px-3 py-2 text-xs text-error">
              <span>{galatPanel}</span>
              <button type="button" onClick={() => setVersi((v) => v + 1)} className="rounded border border-error/30 px-2 py-1 hover:bg-surface">Coba lagi</button>
            </div>
          )}

          {subTab === 'katalog' ? (
            <div className={`relative overflow-x-auto transition-opacity ${memuatPanel ? 'opacity-60' : ''}`}>
              <table className="w-full text-xs">
                <thead className="bg-surface-soft text-left text-muted">
                  <tr>
                    <th className="w-8 px-3 py-2"><input type="checkbox" aria-label="Pilih semua di halaman"
                      checked={semuaHalamanDipilih}
                      onChange={(e) => setDipilih((prev) => {
                        const next = new Map(prev);
                        for (const item of barisKatalog) {
                          if (e.target.checked) next.set(kunciObjek(item), item); else next.delete(kunciObjek(item));
                        }
                        return next;
                      })} /></th>
                    <th className="px-3 py-2">Objek</th><th className="px-3 py-2">Tipe</th><th className="px-3 py-2">Kategori</th><th className="px-3 py-2 text-right">Kolom</th>
                  </tr>
                </thead>
                <tbody>
                  {barisKatalog.map((item) => (
                    <tr key={kunciObjek(item)} className="border-t border-hairline hover:bg-surface-soft/60">
                      <td className="px-3 py-1.5"><input type="checkbox" aria-label={`Pilih ${item.tabel}`} checked={dipilih.has(kunciObjek(item))} onChange={(e) => setDipilih((prev) => {
                        const next = new Map(prev);
                        if (e.target.checked) next.set(kunciObjek(item), item); else next.delete(kunciObjek(item));
                        return next;
                      })} /></td>
                      <td className="px-3 py-1.5 font-mono text-ink">{item.tabel}</td>
                      <td className="px-3 py-1.5 text-muted">{item.tipe}</td>
                      <td className="px-3 py-1.5">
                        {item.kategori_kode?.length
                          ? item.kategori_kode.map((kode) => <span key={kode} className={`${LABEL_BADGE} mr-1 border-primary/30 bg-primary/5 text-primary`}>{kode}</span>)
                          : <span className={`${LABEL_BADGE} border-warning/40 text-warning`}>belum</span>}
                      </td>
                      <td className="px-3 py-1.5 text-right tabular-nums text-muted">{formatAngka(item.jumlah_kolom)}</td>
                    </tr>
                  ))}
                  {barisKatalog.length === 0 && (
                    <tr><td colSpan={5} className="px-3 py-6 text-center text-muted">
                      {memuatPanel ? 'Memuat objek…' : hanyaBelum && !cariDebounce.trim() && !tipe ? 'Semua objek sudah dipetakan pada sumber ini.' : 'Tidak ada objek pada filter ini.'}
                    </td></tr>
                  )}
                </tbody>
              </table>
            </div>
          ) : (
            <div className={`relative overflow-x-auto transition-opacity ${memuatPanel ? 'opacity-60' : ''}`}>
              <table className="w-full text-xs">
                <thead className="bg-surface-soft text-left text-muted"><tr><th className="px-3 py-2">Tipe</th><th className="px-3 py-2">Tabel</th><th className="px-3 py-2">Kolom</th><th className="px-3 py-2">Kategori</th><th className="px-3 py-2" /></tr></thead>
                <tbody>
                  {barisTerpetakan.map((row) => (
                    <tr key={`${row.objek_tipe}|${row.objek_tabel}|${row.objek_kolom || ''}`} className="border-t border-hairline">
                      <td className="px-3 py-1.5 text-muted">{row.objek_tipe}</td>
                      <td className="px-3 py-1.5 font-mono text-ink">{row.objek_tabel}</td>
                      <td className="px-3 py-1.5 font-mono text-muted">{row.objek_kolom || '—'}</td>
                      <td className="px-3 py-1.5"><span className={`${LABEL_BADGE} border-primary/30 bg-primary/5 text-primary`}>{row.kategori_kode}</span></td>
                      <td className="px-3 py-1.5 text-right">
                        <button type="button" disabled={sibuk} onClick={() => lepas([{ tipe: row.objek_tipe, tabel: row.objek_tabel, kolom: row.objek_kolom || null, kategori_id: row.kategori_id }])} className="text-muted hover:text-error" aria-label={`Lepas ${row.objek_tabel}`}>Lepas</button>
                      </td>
                    </tr>
                  ))}
                  {barisTerpetakan.length === 0 && <tr><td colSpan={5} className="px-3 py-6 text-center text-muted">{memuatPanel ? 'Memuat objek…' : 'Belum ada objek terpetakan pada filter ini.'}</td></tr>}
                </tbody>
              </table>
            </div>
          )}

          {undoLepas?.length > 0 && (
            <div className="mx-4 mt-3 flex flex-wrap items-center gap-2 rounded-md border border-warning/40 bg-warning/5 px-3 py-2 text-xs text-warning">
              <span>{formatAngka(undoLepas.length)} pemetaan baru saja dilepas.</span>
              <button type="button" onClick={urungkanLepas} disabled={sibuk} className="ml-auto inline-flex items-center gap-1 rounded border border-warning/40 bg-surface px-2 py-1 hover:bg-warning/10 disabled:opacity-50">
                <Undo2 size={12} /> Urungkan
              </button>
              <button type="button" onClick={() => setUndoLepas(null)} className="rounded border border-warning/40 px-2 py-1 hover:bg-surface">Tutup</button>
            </div>
          )}

          {subTab === 'katalog' && dipilih.size > 0 && (
            <div className="sticky bottom-0 z-10 flex flex-wrap items-center gap-2 border-t border-hairline bg-surface/95 px-4 py-3 backdrop-blur">
              <span className="text-xs font-medium text-ink">{formatAngka(dipilih.size)} objek dipilih</span>
              <select value={tujuan} onChange={(e) => setTujuan(e.target.value)} aria-label="Kategori tujuan" className="max-w-65 rounded-md border border-hairline px-2.5 py-2 text-xs">
                <option value="">Kategori tujuan…</option>
                {datar.map((node) => <option key={node.id} value={node.id}>{'· '.repeat(node.depth)}{node.nama}{node.depth > 0 ? ` (${node.kode})` : ''}</option>)}
              </select>
              <button type="button" onClick={petakan} disabled={sibuk || !tujuan} className={`${tombolUtamaKecil}`}>Petakan terpilih</button>
              <button type="button" onClick={pilihSemuaFilter} disabled={memilihSemua} className={tombolSekunderKecil}>
                {memilihSemua ? <Loader2 size={13} className="animate-spin" /> : null} Pilih semua {formatAngka(katalog?.total ?? 0)} hasil filter
              </button>
              <button type="button" onClick={() => setDipilih(new Map())} className={tombolSekunderKecil}>Bersihkan</button>
              <span className="text-[11px] text-muted">Pilihan tetap tersimpan saat pindah halaman.</span>
            </div>
          )}

          <footer className="flex flex-wrap items-center justify-between gap-2 border-t border-hairline px-4 py-2 text-xs text-muted">
            <span>
              {subTab === 'katalog'
                ? `${formatAngka(katalog?.total ?? 0)} objek · ${formatAngka(katalog?.belum ?? 0)} belum`
                : `${formatAngka(terpetakan?.total ?? 0)} baris`}
            </span>
            <span className="flex items-center gap-2">
              <button type="button" disabled={offset === 0 || memuatPanel} onClick={() => setOffset((v) => Math.max(0, v - 100))} className="rounded border border-hairline px-2 py-1 disabled:opacity-40">Sebelumnya</button>
              <span>hal. {Math.floor(offset / 100) + 1}/{totalHalaman}</span>
              <button type="button" disabled={memuatPanel || offset + 100 >= ((subTab === 'katalog' ? katalog?.total : terpetakan?.total) ?? 0)} onClick={() => setOffset((v) => v + 100)} className="rounded border border-hairline px-2 py-1 disabled:opacity-40">Berikutnya</button>
            </span>
          </footer>
        </section>
  );
}
