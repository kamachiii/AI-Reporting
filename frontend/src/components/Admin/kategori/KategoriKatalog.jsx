// Bagian tab Kategori (dipindah apa adanya dari KategoriTab.jsx, review 4.4).
import { useState } from 'react';
import { ChevronDown, ChevronRight, Filter, Pencil, Plus, Search, Trash2, X } from 'lucide-react';
import { formatAngka } from '../../../utils/kategoriIzin';
import { LABEL_BADGE } from './gayaKategori';
import { tombolUtama } from '../../../utils/adminUi';
import TombolMuatUlang from '../common/TombolMuatUlang';

// Pohon memakai satu titik Tab (roving tabindex): hanya baris aktif yang bisa di-Tab, dan tombol aksinya ikut
// bisa di-Tab hanya di baris itu. Panah atas/bawah pindah baris, kanan/kiri buka/tutup atau ke anak/induk,
// Home/End ke baris pertama/terakhir. Tanpa ini ratusan tombol pohon harus dilewati satu per satu dengan Tab.
function barisTerlihat(pohon) {
  return [...pohon.querySelectorAll('[role="treeitem"]')];
}

function tanganiPanah(event, li) {
  if (event.target !== li) return;
  const pohon = li.closest('[role="tree"]');
  const semua = barisTerlihat(pohon);
  const i = semua.indexOf(li);
  const tombol = li.querySelector(':scope > div [data-buka-tutup]');
  const terbuka = li.getAttribute('aria-expanded') === 'true';
  const fokus = (el) => { if (el) { event.preventDefault(); el.focus(); } };
  switch (event.key) {
    case 'ArrowDown': fokus(semua[i + 1]); break;
    case 'ArrowUp': fokus(semua[i - 1]); break;
    case 'Home': fokus(semua[0]); break;
    case 'End': fokus(semua[semua.length - 1]); break;
    case 'ArrowRight':
      event.preventDefault();
      if (li.hasAttribute('aria-expanded') && !terbuka) tombol?.click();
      else if (terbuka) li.querySelector(':scope > ul > [role="treeitem"]')?.focus();
      break;
    case 'ArrowLeft':
      event.preventDefault();
      if (terbuka) tombol?.click();
      else li.parentElement?.closest('[role="treeitem"]')?.focus();
      break;
    default:
  }
}

function NodePohon({ node, depth, bisaUbah, paksaBuka, aktifId, setAktif, onUbah, onHapus, onTambahSub, onLihatObjek }) {
  const [buka, setBuka] = useState(false);
  const punyaAnak = (node.children || []).length > 0;
  const terbuka = paksaBuka || buka;
  const aktif = aktifId === node.id;
  const tab = aktif ? 0 : -1;
  const ubahBuka = (event) => {
    // Menutup induk dari baris aktif memindahkan titik Tab ke induk itu, supaya pohon tetap bisa dicapai.
    const li = event.currentTarget.closest('[role="treeitem"]');
    if (terbuka && li.querySelector('[role="treeitem"][tabindex="0"]')) setAktif(node.id);
    setBuka((v) => !v);
  };
  return (
    <li
      role="treeitem"
      aria-level={depth + 1}
      aria-expanded={punyaAnak ? terbuka : undefined}
      aria-labelledby={`kategori-${node.id}`}
      tabIndex={tab}
      onFocus={(event) => { event.stopPropagation(); if (!aktif) setAktif(node.id); }}
      onKeyDown={(event) => { event.stopPropagation(); tanganiPanah(event, event.currentTarget); }}
      className="rounded-md outline-none focus-visible:[&>div]:bg-primary/5 focus-visible:[&>div]:ring-2 focus-visible:[&>div]:ring-primary/40"
    >
      <div className="flex items-center gap-2 rounded-md py-1.5 pr-1 max-md:flex-wrap md:whitespace-nowrap" style={{ paddingLeft: depth * 18 }}>
        <button
          type="button"
          data-buka-tutup
          tabIndex={-1}
          onClick={ubahBuka}
          disabled={!punyaAnak}
          aria-hidden="true"
          className="flex h-6 w-6 items-center justify-center rounded text-muted disabled:opacity-30 hover:bg-surface-soft"
        >
          {punyaAnak ? (terbuka ? <ChevronDown size={15} /> : <ChevronRight size={15} />) : <span className="h-1.5 w-1.5 rounded-full bg-hairline" />}
        </button>
        {/* Di HP nama dan kode satu baris yang bisa membungkus; lencana dan tombol ada di baris kedua, dengan target sentuh lebih besar. */}
        <span className="flex min-w-0 gap-2 max-md:flex-1 max-md:flex-row max-md:flex-wrap max-md:items-baseline max-md:gap-x-2 md:items-center">
          <span id={`kategori-${node.id}`} className="text-sm font-medium text-ink">{node.nama}</span>
          <span className="font-mono text-xs text-muted max-md:break-all">{node.kode}</span>
        </span>
        <span className="ml-auto flex items-center gap-2 max-md:w-full max-md:pl-8">
        <span
          title={`${node.objek_jumlah || 0} objek langsung di kategori ini; angka di baris sudah termasuk sub-kategori`}
          className={`${LABEL_BADGE} min-w-18 justify-center tabular-nums max-md:mr-auto ${node.objek_subtree ? 'border-primary/30 bg-primary/5 text-primary' : 'border-hairline text-muted'}`}
        >
          {formatAngka(node.objek_subtree || 0)} objek
        </span>
        {node.is_active === false && <span className={`${LABEL_BADGE} border-error/30 text-error`}>nonaktif</span>}
        {onLihatObjek && (
          <button type="button" tabIndex={tab} onClick={() => onLihatObjek(node)} disabled={!node.objek_subtree} title={node.objek_subtree ? 'Lihat tabel dan view di kategori ini' : 'Belum ada objek di kategori ini'} className="rounded p-1.5 max-md:p-2.5 text-muted hover:bg-surface-soft hover:text-ink focus-visible:ring-2 focus-visible:ring-primary/40 disabled:cursor-not-allowed disabled:opacity-30" aria-label={`Lihat objek kategori ${node.nama}`}><Filter size={14} /></button>
        )}
        {bisaUbah && (
          <span className="flex items-center gap-1">
            <button type="button" tabIndex={tab} onClick={() => onTambahSub(node)} className="rounded p-1.5 max-md:p-2.5 text-muted hover:bg-surface-soft hover:text-ink focus-visible:ring-2 focus-visible:ring-primary/40" aria-label={`Tambah sub-kategori di ${node.nama}`} title="Tambah sub-kategori"><Plus size={14} /></button>
            <button type="button" tabIndex={tab} onClick={() => onUbah(node)} className="rounded p-1.5 max-md:p-2.5 text-muted hover:bg-surface-soft hover:text-ink focus-visible:ring-2 focus-visible:ring-primary/40" aria-label={`Ubah ${node.nama}`} title="Ubah nama"><Pencil size={14} /></button>
            <button type="button" tabIndex={tab} onClick={() => onHapus(node)} className="rounded p-1.5 max-md:p-2.5 text-error/70 hover:bg-error/10 hover:text-error focus-visible:ring-2 focus-visible:ring-primary/40" aria-label={`Hapus ${node.nama}`} title="Hapus"><Trash2 size={14} /></button>
          </span>
        )}
        </span>
      </div>
      {terbuka && punyaAnak && (
        <ul role="group">
          {(node.children || []).map((anak) => (
            <NodePohon key={anak.id} node={anak} depth={depth + 1} bisaUbah={bisaUbah} paksaBuka={paksaBuka} aktifId={aktifId} setAktif={setAktif} onUbah={onUbah} onHapus={onHapus} onTambahSub={onTambahSub} onLihatObjek={onLihatObjek} />
          ))}
        </ul>
      )}
    </li>
  );
}

export default function KategoriKatalog({ bukaTambah, segarkan, sibuk, cariPohon, setCariPohon, pohonTampil, pohon, setUbah, hapusKategori, tambahSub, bisaLihatObjek, lihatObjekKategori }) {
  const [aktifPilihan, setAktif] = useState(null);
  // Baris aktif yang hilang dari pohon (dihapus, tersaring) diganti baris pertama supaya titik Tab selalu ada.
  const adaDiPohon = (daftar) => daftar.some((n) => n.id === aktifPilihan || adaDiPohon(n.children || []));
  const aktifId = aktifPilihan !== null && adaDiPohon(pohonTampil) ? aktifPilihan : pohonTampil[0]?.id;
  return (
      <section className="rounded-xl border border-hairline bg-surface">
        <header className="flex flex-wrap items-center justify-between gap-2 border-b border-hairline px-4 py-3">
          <div>
            <h3 className="font-serif text-lg text-ink">Kategori</h3>
            <p className="mt-1 text-sm text-muted">Kelompok tabel dan view, dengan sub-kategori sedalam yang dibutuhkan. Klik panah untuk membuka. Ikon corong di tiap baris menampilkan objek di kategori itu. Hanya admin sistem yang bisa menambah, mengubah, atau menghapus kategori.</p>
          </div>
          <div className="flex items-center gap-2">
            <button type="button" onClick={bukaTambah} className={tombolUtama}>
              <Plus size={16} aria-hidden="true" /> Tambah kategori
            </button>
            <TombolMuatUlang onClick={segarkan} sibuk={sibuk} />
          </div>
        </header>
        <div className="p-4">
          <label className="mb-2 flex items-center gap-2 rounded-md border border-hairline px-2.5 py-2 focus-within:ring-2 focus-within:ring-primary/40">
            <Search size={14} className="text-muted" aria-hidden="true" />
            <input value={cariPohon} onChange={(e) => setCariPohon(e.target.value)} placeholder="Cari nama atau kode kategori" aria-label="Cari kategori" className="w-full bg-transparent text-sm outline-none" />
            {cariPohon && <button type="button" onClick={() => setCariPohon('')} aria-label="Bersihkan pencarian" className="text-muted hover:text-ink"><X size={14} /></button>}
          </label>
          <div className="overflow-x-auto rounded-md border border-hairline bg-surface p-1 md:max-h-[min(52vh,560px)] md:overflow-auto md:overscroll-contain">
            <ul role="tree" aria-label="Katalog kategori" className="min-w-full space-y-0.5 md:w-max">
              {pohonTampil.length === 0 && <li role="none" className="whitespace-nowrap px-2 py-4 text-sm text-muted">{pohon.length ? 'Tidak ada kategori yang cocok.' : 'Belum ada kategori.'}</li>}
              {pohonTampil.map((node) => (
                <NodePohon key={node.id} node={node} depth={0} bisaUbah paksaBuka={Boolean(cariPohon)} aktifId={aktifId} setAktif={setAktif} onUbah={(n) => setUbah({ id: n.id, nama: n.nama })} onHapus={hapusKategori} onTambahSub={tambahSub} onLihatObjek={bisaLihatObjek ? lihatObjekKategori : undefined} />
              ))}
            </ul>
          </div>
          <p className="mt-2 hidden text-[11px] text-muted md:block">
            Gulir ke bawah untuk kategori lain, dan ke samping bila pohon melebar. Dengan keyboard: panah untuk
            berpindah dan membuka kategori, Tab untuk tombol di baris aktif.
          </p>
        </div>
      </section>
  );
}
