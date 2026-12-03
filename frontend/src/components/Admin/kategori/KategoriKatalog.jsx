// Bagian tab Kategori (dipindah apa adanya dari KategoriTab.jsx, review 4.4).
import { useState } from 'react';
import { ChevronDown, ChevronRight, Filter, Pencil, Plus, RefreshCw, Search, Trash2, X } from 'lucide-react';
import { formatAngka } from '../../../utils/kategoriIzin';
import { LABEL_BADGE } from './gayaKategori';

function NodePohon({ node, depth, bisaUbah, paksaBuka, onUbah, onHapus, onTambahSub, onLihatObjek }) {
  const [buka, setBuka] = useState(depth < 2);
  const punyaAnak = (node.children || []).length > 0;
  const terbuka = paksaBuka || buka;
  return (
    <li>
      <div className="flex items-center gap-2 whitespace-nowrap py-1.5" style={{ paddingLeft: depth * 18 }}>
        <button
          type="button"
          onClick={() => setBuka((v) => !v)}
          disabled={!punyaAnak}
          aria-label={punyaAnak ? (terbuka ? 'Tutup subkategori' : 'Buka subkategori') : 'Tanpa subkategori'}
          aria-expanded={punyaAnak ? terbuka : undefined}
          className="flex h-6 w-6 items-center justify-center rounded text-muted disabled:opacity-30 hover:bg-surface-soft"
        >
          {punyaAnak ? (terbuka ? <ChevronDown size={15} /> : <ChevronRight size={15} />) : <span className="h-1.5 w-1.5 rounded-full bg-hairline" />}
        </button>
        <span className="text-sm font-medium text-ink">{node.nama}</span>
        <span className="font-mono text-xs text-muted">{node.kode}</span>
        <span
          title={`${node.objek_jumlah || 0} objek langsung di kategori ini`}
          className={`${LABEL_BADGE} ml-auto min-w-18 justify-center tabular-nums ${node.objek_subtree ? 'border-primary/30 bg-primary/5 text-primary' : 'border-hairline text-muted'}`}
        >
          {formatAngka(node.objek_subtree || 0)} objek
        </span>
        {node.is_active === false && <span className={`${LABEL_BADGE} border-error/30 text-error`}>nonaktif</span>}
        {onLihatObjek && (
          <button type="button" onClick={() => onLihatObjek(node)} disabled={!node.objek_subtree} title={node.objek_subtree ? 'Lihat objek yang dipetakan ke kategori ini' : 'Belum ada objek terpetakan'} className="rounded p-1.5 text-muted hover:bg-surface-soft hover:text-ink disabled:cursor-not-allowed disabled:opacity-30" aria-label={`Lihat objek kategori ${node.nama}`}><Filter size={14} /></button>
        )}
        {bisaUbah && (
          <span className="flex items-center gap-1">
            <button type="button" onClick={() => onTambahSub(node)} className="rounded p-1.5 text-muted hover:bg-surface-soft hover:text-ink" aria-label={`Tambah sub-kategori di ${node.nama}`} title="Tambah sub-kategori"><Plus size={14} /></button>
            <button type="button" onClick={() => onUbah(node)} className="rounded p-1.5 text-muted hover:bg-surface-soft hover:text-ink" aria-label={`Ubah ${node.nama}`} title="Ubah nama"><Pencil size={14} /></button>
            <button type="button" onClick={() => onHapus(node)} className="rounded p-1.5 text-error/70 hover:bg-error/10 hover:text-error" aria-label={`Hapus ${node.nama}`} title="Hapus"><Trash2 size={14} /></button>
          </span>
        )}
      </div>
      {terbuka && punyaAnak && (
        <ul>
          {(node.children || []).map((anak) => (
            <NodePohon key={anak.id} node={anak} depth={depth + 1} bisaUbah={bisaUbah} paksaBuka={paksaBuka} onUbah={onUbah} onHapus={onHapus} onTambahSub={onTambahSub} onLihatObjek={onLihatObjek} />
          ))}
        </ul>
      )}
    </li>
  );
}

export default function KategoriKatalog({ bukaTambah, segarkan, sibuk, cariPohon, setCariPohon, pohonTampil, pohon, setUbah, hapusKategori, tambahSub, sumberId, lihatObjekKategori }) {
  return (
      <section className="rounded-lg border border-hairline">
        <header className="flex flex-wrap items-center justify-between gap-2 border-b border-hairline px-4 py-3">
          <div>
            <h3 className="text-sm font-semibold text-ink">Katalog kategori</h3>
            <p className="text-xs text-muted">Pohon kategori sedalam apa pun. Hanya admin sistem yang boleh menambah/mengubah/menghapus.</p>
          </div>
          <div className="flex items-center gap-2">
            <button type="button" onClick={bukaTambah} className="inline-flex items-center gap-2 rounded-md bg-primary px-3 py-2 text-xs font-semibold text-on-primary hover:bg-primary/90">
              <Plus size={13} aria-hidden="true" /> Tambah kategori
            </button>
            <button type="button" onClick={segarkan} disabled={sibuk} className="inline-flex items-center gap-2 rounded-md border border-hairline px-3 py-2 text-xs hover:bg-surface-soft disabled:opacity-50">
              <RefreshCw size={13} className={sibuk ? 'animate-spin' : ''} /> Segarkan
            </button>
          </div>
        </header>
        <div className="p-4">
          <label className="mb-2 flex items-center gap-2 rounded-md border border-hairline px-2.5 py-2">
            <Search size={14} className="text-muted" aria-hidden="true" />
            <input value={cariPohon} onChange={(e) => setCariPohon(e.target.value)} placeholder="Cari nama atau kode kategori" aria-label="Cari kategori" className="w-full bg-transparent text-sm outline-none" />
            {cariPohon && <button type="button" onClick={() => setCariPohon('')} aria-label="Bersihkan pencarian" className="text-muted hover:text-ink"><X size={14} /></button>}
          </label>
          <div className="max-h-[min(52vh,560px)] overflow-auto overscroll-contain rounded-md border border-hairline bg-surface p-1">
            <ul className="w-max min-w-full space-y-0.5">
              {pohonTampil.length === 0 && <li className="whitespace-nowrap px-2 py-4 text-sm text-muted">{pohon.length ? 'Tidak ada kategori yang cocok.' : 'Belum ada kategori.'}</li>}
              {pohonTampil.map((node) => (
                <NodePohon key={node.id} node={node} depth={0} bisaUbah paksaBuka={Boolean(cariPohon)} onUbah={(n) => setUbah({ id: n.id, nama: n.nama })} onHapus={hapusKategori} onTambahSub={tambahSub} onLihatObjek={sumberId ? lihatObjekKategori : undefined} />
              ))}
            </ul>
          </div>
          <p className="mt-2 text-[11px] text-muted">
            Gulir ke bawah untuk kategori lain, dan ke samping bila pohon melebar.
          </p>
        </div>
      </section>
  );
}
