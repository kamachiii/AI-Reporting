import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import {
  ChevronDown, ChevronRight, Database, Download, Filter, Loader2, Pencil, Plus,
  RefreshCw, Search, ShieldCheck, Trash2, Undo2, X,
} from 'lucide-react';

import { api } from '../../../services/api';
import { notify } from '../../../utils/notification';
import useDebounce from '../../../hooks/useDebounce';
import useKonfirmasi from '../../../hooks/useKonfirmasi';
import { formatAngka, saringPohon, usulkanKode } from '../../../utils/kategoriIzin';
import ResourceError from '../common/ResourceError';

import ModalFrame from '../common/ModalFrame';
import PemilihData from '../common/PemilihData';

const LABEL_BADGE = 'inline-flex items-center gap-1 rounded-full border border-hairline px-2 py-0.5 text-[11px] font-medium';

function ratakan(nodes, depth = 0) {
  return nodes.flatMap((node) => [
    { ...node, depth },
    ...ratakan(node.children || [], depth + 1),
  ]);
}

function pesanGalat(error, bawaan) {
  return error?.response?.data?.detail || bawaan;
}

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

export default function KategoriTab() {
  const { tanya, dialog } = useKonfirmasi();
  const [searchParams, setSearchParams] = useSearchParams();
  const [pohon, setPohon] = useState([]);
  const [sumber, setSumber] = useState([]);
  const [sumberId, setSumberId] = useState(() => searchParams.get('sumber') || '');
  const [katalog, setKatalog] = useState(null);
  const [terpetakan, setTerpetakan] = useState(null);
  const [subTab, setSubTab] = useState(() => (searchParams.get('sub') === 'terpetakan' ? 'terpetakan' : 'katalog'));
  const [cari, setCari] = useState('');
  const cariDebounce = useDebounce(cari, 350);
  const [cariPohon, setCariPohon] = useState('');
  const [hanyaBelum, setHanyaBelum] = useState(true);
  const [tipe, setTipe] = useState('');
  const [offset, setOffset] = useState(() => Math.max(0, Number(searchParams.get('hal') || 0)));
  const [dipilih, setDipilih] = useState(() => new Map());
  const [kategoriFilter, setKategoriFilter] = useState(null);
  const [undoLepas, setUndoLepas] = useState(null);
  const [memilihSemua, setMemilihSemua] = useState(false);
  const [tujuan, setTujuan] = useState('');
  const [memuat, setMemuat] = useState(true);
  const [memuatPanel, setMemuatPanel] = useState(false);
  const [sibuk, setSibuk] = useState(false);
  const [galat, setGalat] = useState('');
  const [galatPanel, setGalatPanel] = useState('');
  const [versi, setVersi] = useState(0);
  const [baru, setBaru] = useState({ nama: '', kode: '', parent: '' });
  const [tambahTerbuka, setTambahTerbuka] = useState(false);
  const [ubah, setUbah] = useState(null);
  const [pratinjau, setPratinjau] = useState(null);
  // Pratinjau per cabang: cabang yang mencabut kategori punya angka berbeda.
  const [cabangPratinjau, setCabangPratinjau] = useState('');
  const [sumberAktivasi, setSumberAktivasi] = useState(null);
  // Aktivasi fail-closed: dua langkah (pratinjau -> centang pernyataan).
  const [setujuAktivasi, setSetujuAktivasi] = useState(false);
  const [bukaSemuaPratinjau, setBukaSemuaPratinjau] = useState(false);
  // Bagian status sumber dilipat secara bawaan supaya halaman tidak memanjang;
  // isinya tetap satu klik.
  const [bukaSumber, setBukaSumber] = useState(false);
  const panelRef = useRef(null);

  const datar = useMemo(() => ratakan(pohon), [pohon]);
  const pohonTampil = useMemo(() => saringPohon(pohon, cariPohon), [pohon, cariPohon]);
  const sumberAktif = sumber.find((s) => String(s.id) === String(sumberId)) || null;

  // Sumber/subtab/halaman disimpan di URL supaya refresh & back tidak kehilangan konteks.
  useEffect(() => {
    const next = new URLSearchParams();
    if (sumberId) next.set('sumber', sumberId);
    if (subTab !== 'katalog') next.set('sub', subTab);
    if (offset) next.set('hal', String(offset));
    setSearchParams(next, { replace: true });
  }, [sumberId, subTab, offset, setSearchParams]);

  const muatKategori = useCallback(async () => {
    const data = await api.getKategori();
    const items = Array.isArray(data?.items) ? data.items : [];
    const hitung = (nodes) => nodes.map((node) => {
      const anak = hitung(node.children || []);
      const total = (node.objek_jumlah || 0)
        + anak.reduce((jumlah, item) => jumlah + item.objek_subtree, 0);
      return { ...node, children: anak, objek_subtree: total };
    });
    setPohon(hitung(items));
  }, []);

  const muatSumber = useCallback(async () => {
    const data = await api.getKategoriSumber();
    setSumber(Array.isArray(data?.items) ? data.items : []);
  }, []);

  useEffect(() => {
    let batal = false;
    (async () => {
      setMemuat(true);
      setGalat('');
      try {
        await Promise.all([muatKategori(), muatSumber()]);
      } catch (error) {
        if (!batal) setGalat(pesanGalat(error, 'Katalog kategori gagal dimuat.'));
      } finally {
        if (!batal) setMemuat(false);
      }
    })();
    return () => { batal = true; };
  }, [muatKategori, muatSumber, versi]);

  // Ganti filter -> kembali ke halaman pertama dan kosongkan pilihan. Dilakukan
  // saat render (bukan di effect) supaya daftar hanya dimuat sekali per filter.
  const kunciFilter = JSON.stringify([
    sumberId, hanyaBelum, tipe, cariDebounce, subTab, kategoriFilter?.ids?.join(',') ?? '',
  ]);
  const [kunciFilterLama, setKunciFilterLama] = useState(kunciFilter);
  if (kunciFilterLama !== kunciFilter) {
    setKunciFilterLama(kunciFilter);
    setOffset(0);
    setDipilih(new Map());
    setUndoLepas(null);
  }

  // Daftar objek dimuat per panel; kegagalan di sini TIDAK boleh menghapus
  // pohon kategori & daftar sumber (dulu satu error -> seluruh tab blank).
  useEffect(() => {
    if (!sumberId) return undefined;
    let batal = false;
    (async () => {
      setMemuatPanel(true);
      setGalatPanel('');
      try {
        if (subTab === 'katalog') {
          const params = { limit: 100, offset, hanya_belum: hanyaBelum };
          if (cariDebounce.trim()) params.cari = cariDebounce.trim();
          if (tipe) params.tipe = tipe;
          const data = await api.getKategoriKatalog(sumberId, params);
          if (!batal) setKatalog(data);
        } else {
          const params = { limit: 100, offset };
          if (cariDebounce.trim()) params.cari = cariDebounce.trim();
          if (kategoriFilter) params.kategori_ids = kategoriFilter.ids.join(',');
          const data = await api.getKategoriObjek(sumberId, params);
          if (!batal) setTerpetakan(data);
        }
      } catch (error) {
        if (!batal) setGalatPanel(pesanGalat(error, 'Daftar objek gagal dimuat.'));
      } finally {
        if (!batal) setMemuatPanel(false);
      }
    })();
    return () => { batal = true; };
  }, [sumberId, subTab, offset, hanyaBelum, tipe, cariDebounce, kategoriFilter, versi]);

  const segarkan = async () => {
    setSibuk(true);
    try {
      await Promise.all([muatSumber(), muatKategori()]);
      setVersi((v) => v + 1);
    } catch (error) {
      notify.error(pesanGalat(error, 'Gagal menyegarkan data.'));
    } finally {
      setSibuk(false);
    }
  };

  const tambahKategori = async (event) => {
    event.preventDefault();
    if (!baru.nama.trim()) return;
    setSibuk(true);
    try {
      await api.createKategori({
        nama: baru.nama.trim(),
        kode: baru.kode.trim() || null,
        parent_id: baru.parent ? Number(baru.parent) : null,
      });
      setBaru({ nama: '', kode: '', parent: '' });
      setTambahTerbuka(false);
      await muatKategori();
      notify.success('Kategori ditambahkan.');
    } catch (error) {
      notify.error(pesanGalat(error, 'Kategori gagal ditambahkan.'));
    } finally {
      setSibuk(false);
    }
  };

  const simpanUbah = async () => {
    if (!ubah?.nama?.trim()) return;
    setSibuk(true);
    try {
      await api.updateKategori(ubah.id, { nama: ubah.nama.trim() });
      setUbah(null);
      await muatKategori();
      notify.success('Nama kategori diperbarui.');
    } catch (error) {
      notify.error(pesanGalat(error, 'Kategori gagal diubah.'));
    } finally {
      setSibuk(false);
    }
  };

  const hapusKategori = async (node) => {
    const ya = await tanya({
      judul: 'Hapus kategori',
      pesan: `"${node.nama}" hanya bisa dihapus bila tidak punya sub-kategori,`
        + ' pemetaan objek, atau pemberian role. Tindakan ini permanen.',
      teksYa: 'Hapus kategori',
    });
    if (!ya) return;
    setSibuk(true);
    try {
      await api.deleteKategori(node.id);
      await Promise.all([muatKategori(), muatSumber()]);
      notify.success('Kategori dihapus.');
    } catch (error) {
      notify.error(pesanGalat(error, 'Kategori gagal dihapus.'));
    } finally {
      setSibuk(false);
    }
  };

  const tambahSub = (node) => {
    setBaru({ nama: '', kode: '', parent: String(node.id) });
    setTambahTerbuka(true);
  };

  const bukaTambah = () => {
    setBaru({ nama: '', kode: '', parent: '' });
    setTambahTerbuka(true);
  };

  const tutupTambah = () => {
    setTambahTerbuka(false);
    setBaru({ nama: '', kode: '', parent: '' });
  };

  const kunciObjek = (item) => `${item.tipe}|${item.tabel.toLowerCase()}`;

  const petakan = async () => {
    if (!tujuan) return notify.error('Pilih kategori tujuan dulu.');
    const objek = [...dipilih.values()];
    if (!objek.length) return notify.error('Belum ada objek yang dipilih.');
    setSibuk(true);
    try {
      const hasil = await api.petakanObjek(sumberId, {
        kategori_id: Number(tujuan),
        objek: objek.map((i) => ({ tipe: i.tipe, tabel: i.tabel, kolom: null })),
        ganti: false,
      });
      notify.success(`${hasil?.masuk ?? objek.length} objek dipetakan.`);
      setDipilih(new Map());
      setVersi((v) => v + 1);
      await muatSumber();
    } catch (error) {
      notify.error(pesanGalat(error, 'Pemetaan gagal disimpan.'));
    } finally {
      setSibuk(false);
    }
  };

  // "Pilih semua hasil filter" menelusuri seluruh halaman katalog (bukan
  // hanya 100 baris yang terlihat), supaya tidak ada pemetaan yang terlewat.
  const pilihSemuaFilter = async () => {
    setMemilihSemua(true);
    try {
      const params = { limit: 1000, offset: 0, hanya_belum: hanyaBelum };
      if (cariDebounce.trim()) params.cari = cariDebounce.trim();
      if (tipe) params.tipe = tipe;
      const next = new Map(dipilih);
      let halaman = await api.getKategoriKatalog(sumberId, params);
      let dimuat = 0;
      for (;;) {
        for (const item of halaman.items || []) next.set(kunciObjek(item), item);
        dimuat += (halaman.items || []).length;
        if (dimuat >= (halaman.total || 0) || !(halaman.items || []).length) break;
        halaman = await api.getKategoriKatalog(sumberId, { ...params, offset: dimuat });
      }
      setDipilih(next);
      notify.success(`${formatAngka(next.size)} objek dipilih.`);
    } catch (error) {
      notify.error(pesanGalat(error, 'Gagal memilih semua hasil filter.'));
    } finally {
      setMemilihSemua(false);
    }
  };

  const lepas = async (objek) => {
    if (!objek.length) return;
    const ya = await tanya({
      judul: 'Lepas pemetaan',
      pesan: `${objek.length} objek akan dilepas dari kategori ini.`
        + ' Role yang mengandalkan kategori ini bisa kehilangan akses.'
        + ' Pemetaan bisa dikembalikan lewat tombol Urungkan sesudahnya.',
      teksYa: 'Lepas pemetaan',
    });
    if (!ya) return;
    setSibuk(true);
    try {
      const hasil = await api.lepasPemetaan(sumberId, { objek });
      notify.success(`${hasil?.dilepas ?? 0} pemetaan dilepas.`);
      setUndoLepas(objek);
      setDipilih(new Map());
      setVersi((v) => v + 1);
      await muatSumber();
    } catch (error) {
      notify.error(pesanGalat(error, 'Pemetaan gagal dilepas.'));
    } finally {
      setSibuk(false);
    }
  };

  const urungkanLepas = async () => {
    if (!undoLepas?.length) return;
    setSibuk(true);
    try {
      const perKategori = new Map();
      for (const item of undoLepas) {
        if (!item.kategori_id) continue;
        const daftar = perKategori.get(item.kategori_id) || [];
        daftar.push({ tipe: item.tipe, tabel: item.tabel, kolom: item.kolom || null });
        perKategori.set(item.kategori_id, daftar);
      }
      for (const [kategoriId, objek] of perKategori) {
        await api.petakanObjek(sumberId, { kategori_id: Number(kategoriId), objek, ganti: false });
      }
      notify.success('Pemetaan dikembalikan.');
      setUndoLepas(null);
      setVersi((v) => v + 1);
      await muatSumber();
    } catch (error) {
      notify.error(pesanGalat(error, 'Gagal mengembalikan pemetaan.'));
    } finally {
      setSibuk(false);
    }
  };

  const mintaAktivasi = async (item, cabang = '') => {
    setSibuk(true);
    setSumberAktivasi(item);
    setBukaSemuaPratinjau(false);
    try {
      setSetujuAktivasi(false);
      setCabangPratinjau(cabang);
      setPratinjau(await api.getPratinjauAktivasi(item.id, cabang));
    } catch (error) {
      notify.error(pesanGalat(error, 'Pratinjau aktivasi gagal dimuat.'));
      setSumberAktivasi(null);
    } finally {
      setSibuk(false);
    }
  };

  const gantiCabangPratinjau = async (kode) => {
    if (!sumberAktivasi) return;
    setSibuk(true);
    try {
      setCabangPratinjau(kode);
      setPratinjau(await api.getPratinjauAktivasi(sumberAktivasi.id, kode));
    } catch (error) {
      notify.error(pesanGalat(error, 'Pratinjau cabang gagal dimuat.'));
    } finally {
      setSibuk(false);
    }
  };

  const ubahMode = async (item, mode) => {
    setSibuk(true);
    try {
      await api.setModeSumber(item.id, mode);
      notify.success(mode === 'kategori' ? 'Sumber kini memakai izin kategori.' : 'Sumber kembali memakai izin lama.');
      setPratinjau(null);
      setSumberAktivasi(null);
      await muatSumber();
      setVersi((v) => v + 1);
    } catch (error) {
      notify.error(pesanGalat(error, 'Mode sumber gagal diubah.'));
    } finally {
      setSibuk(false);
    }
  };

  const unduhPratinjau = () => {
    const baris = [['role', 'cabang', 'pengguna', 'izin_lama', 'izin_kategori', 'ditutup', 'contoh_ditutup']];
    const cabangAktif = cabangPratinjau || 'semua';
    for (const item of pratinjau?.items || []) {
      baris.push([item.role, cabangAktif, item.pengguna, item.lama_jumlah,
        item.kategori_jumlah, item.ditutup_total, (item.ditutup || []).join(' ')]);
      for (const c of item.per_cabang || []) {
        baris.push([item.role, c.branch_code, item.pengguna, item.lama_jumlah,
          c.kategori_jumlah, c.ditutup_total, (c.ditutup || []).join(' ')]);
      }
    }
    const csv = baris.map((row) => row.map((sel) => `"${String(sel ?? '').replaceAll('"', '""')}"`).join(',')).join('\n');
    const blob = new Blob([csv], { type: 'text/csv;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const tautan = document.createElement('a');
    tautan.href = url;
    tautan.download = `dampak-aktivasi-${sumberAktivasi?.name || 'sumber'}.csv`;
    tautan.click();
    URL.revokeObjectURL(url);
  };

  const bukaPemetaan = (item) => {
    setSumberId(String(item.id));
    setSubTab('katalog');
    setOffset(0);
    setTimeout(() => panelRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' }), 50);
  };

  const lihatObjekKategori = (node) => {
    const ids = [];
    const jalan = (item) => { ids.push(item.id); (item.children || []).forEach(jalan); };
    jalan(node);
    setKategoriFilter({ id: node.id, nama: node.nama, ids: ids.slice(0, 500) });
    setSubTab('terpetakan');
    setOffset(0);
    setTimeout(() => panelRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' }), 50);
  };

  useEffect(() => {
    if (!ubah) return undefined;
    const onKey = (event) => { if (event.key === 'Escape') setUbah(null); };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [ubah]);

  if (memuat) return <div className="flex items-center gap-2 text-sm text-muted"><Loader2 size={16} className="animate-spin" /> Memuat katalog…</div>;
  if (galat) return <ResourceError title="Katalog kategori belum bisa dimuat" description={galat} onRetry={segarkan} busy={sibuk} />;

  const totalHalaman = Math.max(1, Math.ceil(((subTab === 'katalog' ? katalog?.total : terpetakan?.total) || 0) / 100));
  const barisKatalog = katalog?.items || [];
  const barisTerpetakan = terpetakan?.items || [];
  const semuaHalamanDipilih = barisKatalog.length > 0 && barisKatalog.every((i) => dipilih.has(kunciObjek(i)));

  return (
    <div className="space-y-6">
      <section className="rounded-lg border border-hairline">
        <header className="flex flex-wrap items-center justify-between gap-2 border-b border-hairline px-4 py-3">
          <div>
            <h3 className="text-sm font-semibold text-ink">Katalog kategori</h3>
            <p className="text-xs text-muted">Pohon kategori sedalam apa pun. Hanya admin sistem yang boleh menambah/mengubah/menghapus.</p>
          </div>
          <div className="flex items-center gap-2">
            <button type="button" onClick={bukaTambah} className="inline-flex items-center gap-2 rounded-md bg-primary px-3 py-2 text-xs font-semibold text-white hover:bg-primary/90">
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
          {/* Wadah bergulir sendiri: pohon bisa ratusan baris dan melebar ke
              kanan karena kedalaman; halaman tidak ikut memanjang. */}
          <div className="max-h-[min(52vh,560px)] overflow-auto overscroll-contain rounded-md border border-hairline bg-white p-1">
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

      <section className="rounded-lg border border-hairline">
        <header className="flex flex-wrap items-center justify-between gap-2 px-4 py-3">
          <div>
            <h3 className="text-sm font-semibold text-ink">Sumber data & status pemetaan</h3>
            <p className="text-xs text-muted">Migrasi bertahap per sumber: mode “lama” memakai izin role lama; mode “kategori” menutup objek yang belum dipetakan.</p>
          </div>
          <button
            type="button"
            onClick={() => setBukaSumber((sekarang) => !sekarang)}
            aria-expanded={bukaSumber}
            className="rounded-md border border-hairline px-3 py-1.5 text-xs text-body hover:bg-surface-soft"
          >
            {bukaSumber ? 'Sembunyikan' : `Tampilkan ${sumber.length} sumber`}
          </button>
        </header>
        {bukaSumber && (
        <div className="divide-y divide-hairline border-t border-hairline">
          {sumber.map((item) => {
            const ringkas = item.ringkasan || {};
            const belum = ringkas.belum_dipetakan ?? 0;
            const adaKatalog = ringkas.katalog_tersedia !== false && (ringkas.katalog_tabel ?? 0) > 0;
            const bisaAktivasi = adaKatalog && belum === 0;
            return (
              <div key={item.id} className="flex flex-wrap items-center gap-3 px-4 py-3">
                <Database size={16} className="text-muted" aria-hidden="true" />
                <div className="min-w-0 flex-1">
                  <p className="truncate text-sm font-medium text-ink">{item.name}</p>
                  <p className="text-xs text-muted">{item.db_engine} · {item.db_name} · {formatAngka(ringkas.tabel_dipetakan ?? 0)}/{formatAngka(ringkas.katalog_tabel ?? 0)} objek dipetakan</p>
                </div>
                <span className={`${LABEL_BADGE} ${item.mode === 'kategori' ? 'border-primary/30 bg-primary/5 text-primary' : 'border-hairline text-muted'}`}>
                  <ShieldCheck size={12} /> mode {item.mode}
                </span>
                <span className={`${LABEL_BADGE} ${!adaKatalog ? 'border-warning/40 text-warning' : belum ? 'border-warning/40 text-warning' : 'border-success/30 text-success'}`}>
                  {!adaKatalog ? 'katalog belum tersedia' : belum ? `${formatAngka(belum)} belum` : 'tuntas'}
                </span>
                <div className="flex flex-wrap items-center gap-2">
                  <button type="button" onClick={() => bukaPemetaan(item)} className="rounded-md border border-hairline px-3 py-1.5 text-xs hover:bg-surface-soft">Kelola pemetaan</button>
                  {item.mode === 'kategori' ? (
                    <button type="button" disabled={sibuk} onClick={() => ubahMode(item, 'lama')} className="rounded-md border border-hairline px-3 py-1.5 text-xs text-muted hover:bg-surface-soft disabled:opacity-50">Kembalikan ke lama</button>
                  ) : (
                    <button
                      type="button"
                      disabled={sibuk || !bisaAktivasi}
                      title={!adaKatalog ? 'Katalog skema belum tersedia. Panen skema dulu' : belum ? 'Lengkapi pemetaan dulu' : 'Aktifkan mode kategori'}
                      onClick={() => mintaAktivasi(item)}
                      className={`rounded-md border px-3 py-1.5 text-xs font-semibold ${sibuk || !bisaAktivasi ? 'cursor-not-allowed border-hairline bg-surface-soft text-muted' : 'border-primary bg-primary text-white hover:bg-primary/90'}`}
                    >
                      Aktifkan kategori
                    </button>
                  )}
                </div>
              </div>
            );
          })}
        </div>
        )}
      </section>

      {sumberAktivasi && pratinjau && (
        <section className="rounded-lg border border-warning/40 bg-warning/5 p-4">
          <div className="flex items-start justify-between gap-3">
            <div>
              <h3 className="text-sm font-semibold text-ink">Pratinjau aktivasi · {sumberAktivasi.name}</h3>
              <p className="text-xs text-muted">Aktivasi berlaku langsung untuk semua kueri. Tanpa pemberian kategori, role kehilangan akses data (fail-closed).</p>
              <label className="mt-2 flex flex-wrap items-center gap-2 text-xs text-muted">
                Cabang
                <select
                  value={cabangPratinjau}
                  onChange={(event) => gantiCabangPratinjau(event.target.value)}
                  disabled={sibuk}
                  className="rounded-md border border-hairline bg-white px-2 py-1 text-xs text-ink"
                  aria-label="Cabang untuk pratinjau"
                >
                  <option value="">Semua cabang (tingkat perusahaan)</option>
                  {(pratinjau.cabang || []).map((c) => (
                    <option key={c.code} value={c.code}>{c.code} · {c.name}</option>
                  ))}
                </select>
                {cabangPratinjau && (
                  <span className="text-[11px] text-warning">Angka di bawah hanya untuk cabang ini.</span>
                )}
              </label>
            </div>
            <button type="button" onClick={() => { setPratinjau(null); setSumberAktivasi(null); setSetujuAktivasi(false); setCabangPratinjau(''); }} className="rounded p-1 text-muted hover:bg-white" aria-label="Tutup pratinjau"><X size={15} /></button>
          </div>

          <div className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-4">
            {[
              ['role', pratinjau.ringkas?.role, 'role'],
              ['pengguna', pratinjau.ringkas?.pengguna, 'pengguna aktif'],
              ['ditutup', pratinjau.ringkas?.ditutup, 'objek ditutup'],
              ['grant', (pratinjau.items || []).filter((i) => i.kategori_jumlah === 0).length, 'role tanpa grant'],
            ].map(([kunci, nilai, label]) => (
              <div key={kunci} className="rounded-md border border-hairline bg-white px-3 py-2">
                <p className="text-sm font-semibold text-ink tabular-nums">{formatAngka(nilai ?? 0)}</p>
                <p className="text-[11px] text-muted">{label}</p>
              </div>
            ))}
          </div>

          {(pratinjau.items || []).every((i) => i.kategori_jumlah === 0) && (
            <p className="mt-2 rounded-md border border-error/30 bg-error/5 px-3 py-2 text-xs text-error">
              Belum ada satu pun kategori yang diberikan ke role. Mengaktifkan sekarang membuat semua role bisnis kehilangan akses data.
            </p>
          )}

          <div className="mt-3 max-h-64 overflow-auto rounded-md border border-hairline bg-white">
            <table className="w-full text-xs">
              <thead className="sticky top-0 bg-surface-soft text-left text-muted">
                <tr><th className="px-3 py-2">Role</th><th className="px-3 py-2 text-right">Pengguna</th><th className="px-3 py-2 text-right">Izin lama</th><th className="px-3 py-2 text-right">Izin kategori</th><th className="px-3 py-2 text-right">Ditutup</th></tr>
              </thead>
              <tbody>
                {(pratinjau.items || []).map((row) => (
                  <tr key={row.role} className="border-t border-hairline">
                    <td className="px-3 py-1.5 font-mono">{row.role}</td>
                    <td className="px-3 py-1.5 text-right tabular-nums">{formatAngka(row.pengguna)}</td>
                    <td className="px-3 py-1.5 text-right tabular-nums">{formatAngka(row.lama_jumlah)}</td>
                    <td className={`px-3 py-1.5 text-right tabular-nums ${row.kategori_jumlah === 0 ? 'text-error' : ''}`}>{formatAngka(row.kategori_jumlah)}</td>
                    <td className={`px-3 py-1.5 text-right tabular-nums ${row.ditutup_total ? 'text-warning' : ''}`}>{formatAngka(row.ditutup_total)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {!cabangPratinjau && (pratinjau.items || []).some((i) => (i.per_cabang || []).length > 0) && (
            <div className="mt-3 overflow-x-auto rounded-md border border-hairline bg-white">
              <p className="border-b border-hairline px-3 py-2 text-xs font-semibold text-ink">
                Cabang yang mencabut kategori (deny menang atas hak perusahaan)
              </p>
              <table className="w-full min-w-140 text-xs">
                <thead className="bg-surface-soft text-left text-muted">
                  <tr><th className="px-3 py-1.5">Role</th><th className="px-3 py-1.5">Cabang</th><th className="px-3 py-1.5 text-right">Izin kategori</th><th className="px-3 py-1.5 text-right">Ditutup</th></tr>
                </thead>
                <tbody>
                  {(pratinjau.items || []).flatMap((row) => (row.per_cabang || []).map((c) => (
                    <tr key={`${row.role}-${c.branch_code}`} className="border-t border-hairline">
                      <td className="px-3 py-1.5 font-mono">{row.role}</td>
                      <td className="px-3 py-1.5">{c.branch_code} · {c.branch_name || '-'}</td>
                      <td className="px-3 py-1.5 text-right tabular-nums">{formatAngka(c.kategori_jumlah)}</td>
                      <td className="px-3 py-1.5 text-right tabular-nums text-warning">{formatAngka(c.ditutup_total)}</td>
                    </tr>
                  )))}
                </tbody>
              </table>
              {(pratinjau.items || []).some((i) => i.per_cabang_lebih) && (
                <p className="px-3 py-2 text-[11px] text-muted">Sebagian cabang tidak ditampilkan karena melebihi batas 30 baris per role.</p>
              )}
            </div>
          )}

          <div className="mt-2 flex flex-wrap items-center justify-between gap-2">
            <button type="button" onClick={() => setBukaSemuaPratinjau((v) => !v)} className="rounded-md border border-hairline px-3 py-1.5 text-xs hover:bg-white">
              {bukaSemuaPratinjau ? 'Sembunyikan' : 'Lihat'} daftar objek yang ditutup
            </button>
            <button type="button" onClick={unduhPratinjau} className="inline-flex items-center gap-1.5 rounded-md border border-hairline px-3 py-1.5 text-xs hover:bg-white">
              <Download size={13} /> Unduh CSV
            </button>
          </div>

          {bukaSemuaPratinjau && (
            <div className="mt-2 max-h-56 space-y-2 overflow-y-auto rounded-md border border-hairline bg-white p-3 text-xs">
              {(pratinjau.items || []).map((row) => (
                <details key={`rinci-${row.role}`}>
                  <summary className="cursor-pointer font-medium">{row.role} · {formatAngka(row.ditutup_total)} objek ditutup</summary>
                  <p className="mt-1 wrap-break-word font-mono text-[11px] text-muted">
                    {(row.ditutup || []).join(', ') || '—'}
                    {row.ditutup_lebih ? ` … dan ${formatAngka(row.ditutup_lebih)} lainnya` : ''}
                  </p>
                </details>
              ))}
            </div>
          )}

          <label className="mt-3 flex items-start gap-2 rounded-md border border-warning/40 bg-white px-3 py-2 text-xs text-ink">
            <input
              type="checkbox"
              checked={setujuAktivasi}
              onChange={(event) => setSetujuAktivasi(event.target.checked)}
              className="mt-0.5"
            />
            <span>
              Saya paham aktivasi ini berlaku langsung: setiap role bisnis yang belum
              diberi kategori akan kehilangan akses data pada sumber ini.
            </span>
          </label>

          <div className="mt-3 flex flex-wrap items-center justify-end gap-2">
            <span className="mr-auto text-[11px] text-muted">
              {setujuAktivasi ? 'Langkah 2 dari 2 siap.' : 'Langkah 1 dari 2: baca pratinjau, lalu centang pernyataan.'}
            </span>
            <button type="button" onClick={() => { setPratinjau(null); setSumberAktivasi(null); setSetujuAktivasi(false); setCabangPratinjau(''); }} className="rounded-md border border-hairline px-3 py-2 text-xs hover:bg-white">Batal</button>
            <button type="button" onClick={() => ubahMode(sumberAktivasi, 'kategori')} disabled={sibuk || !setujuAktivasi} title={setujuAktivasi ? 'Aktifkan mode kategori' : 'Centang pernyataan lebih dulu'} className="rounded-md border border-primary bg-primary px-3 py-2 text-xs font-semibold text-white hover:bg-primary/90 disabled:cursor-not-allowed disabled:border-hairline disabled:bg-surface-soft disabled:text-muted">Aktifkan sekarang</button>
          </div>
        </section>
      )}

      {sumberAktif && (
        <section ref={panelRef} className="scroll-mt-4 rounded-lg border border-hairline">
          <header className="flex flex-wrap items-center gap-3 border-b border-hairline px-4 py-3">
            <div className="min-w-0 flex-1">
              <h3 className="text-sm font-semibold text-ink">Pemetaan objek · {sumberAktif.name}</h3>
              <p className="text-xs text-muted">Centang objek lalu petakan ke kategori. Objek boleh masuk lebih dari satu kategori (union).</p>
            </div>
            <div className="flex rounded-md border border-hairline p-0.5 text-xs">
              <button type="button" onClick={() => { setSubTab('katalog'); setKategoriFilter(null); }} className={`rounded px-3 py-1.5 ${subTab === 'katalog' ? 'bg-primary/10 text-primary' : 'text-muted'}`}>Katalog</button>
              <button type="button" onClick={() => setSubTab('terpetakan')} className={`rounded px-3 py-1.5 ${subTab === 'terpetakan' ? 'bg-primary/10 text-primary' : 'text-muted'}`}>Terpetakan</button>
            </div>
            <button type="button" onClick={() => { setSumberId(''); setKatalog(null); setTerpetakan(null); setKategoriFilter(null); }} className="rounded p-1.5 text-muted hover:bg-surface-soft" aria-label="Tutup panel pemetaan"><X size={15} /></button>
          </header>

          {kategoriFilter && (
            <div className="flex flex-wrap items-center gap-2 border-b border-hairline bg-primary/5 px-4 py-2 text-xs text-primary">
              <Filter size={13} />
              <span>Objek di kategori <span className="font-medium">{kategoriFilter.nama}</span> (termasuk sub-kategori)</span>
              <button type="button" onClick={() => setKategoriFilter(null)} className="ml-auto inline-flex items-center gap-1 rounded border border-primary/30 px-2 py-0.5 hover:bg-white">Hapus filter <X size={12} /></button>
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
                <label className="flex items-center gap-2 text-xs text-muted"><input type="checkbox" checked={hanyaBelum} onChange={(e) => setHanyaBelum(e.target.checked)} /> Hanya belum dipetakan</label>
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
              <button type="button" onClick={() => setVersi((v) => v + 1)} className="rounded border border-error/30 px-2 py-1 hover:bg-white">Coba lagi</button>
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
              <button type="button" onClick={urungkanLepas} disabled={sibuk} className="ml-auto inline-flex items-center gap-1 rounded border border-warning/40 bg-white px-2 py-1 hover:bg-warning/10 disabled:opacity-50">
                <Undo2 size={12} /> Urungkan
              </button>
              <button type="button" onClick={() => setUndoLepas(null)} className="rounded border border-warning/40 px-2 py-1 hover:bg-white">Tutup</button>
            </div>
          )}

          {subTab === 'katalog' && dipilih.size > 0 && (
            <div className="sticky bottom-0 z-10 flex flex-wrap items-center gap-2 border-t border-hairline bg-white/95 px-4 py-3 backdrop-blur">
              <span className="text-xs font-medium text-ink">{formatAngka(dipilih.size)} objek dipilih</span>
              <select value={tujuan} onChange={(e) => setTujuan(e.target.value)} aria-label="Kategori tujuan" className="max-w-65 rounded-md border border-hairline px-2.5 py-2 text-xs">
                <option value="">Kategori tujuan…</option>
                {datar.map((node) => <option key={node.id} value={node.id}>{'· '.repeat(node.depth)}{node.nama}</option>)}
              </select>
              <button type="button" onClick={petakan} disabled={sibuk || !tujuan} className="rounded-md border border-primary bg-primary px-3 py-2 text-xs font-semibold text-white hover:bg-primary/90 disabled:opacity-50">Petakan terpilih</button>
              <button type="button" onClick={pilihSemuaFilter} disabled={memilihSemua} className="inline-flex items-center gap-1.5 rounded-md border border-hairline px-3 py-2 text-xs hover:bg-surface-soft disabled:opacity-50">
                {memilihSemua ? <Loader2 size={13} className="animate-spin" /> : null} Pilih semua {formatAngka(katalog?.total ?? 0)} hasil filter
              </button>
              <button type="button" onClick={() => setDipilih(new Map())} className="rounded-md border border-hairline px-3 py-2 text-xs hover:bg-surface-soft">Bersihkan</button>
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
      )}

      <ModalFrame
        open={tambahTerbuka}
        onClose={tutupTambah}
        sibuk={sibuk}
        labelId="judul-tambah-kategori"
        panelClassName="max-w-md max-h-[calc(100vh-2rem)] overflow-y-auto"
      >
        {tambahTerbuka && (
          <form onSubmit={tambahKategori} className="w-full space-y-3 rounded-lg bg-white p-5 shadow-lg">
            <div>
              <h3 id="judul-tambah-kategori" className="text-sm font-semibold text-ink">Tambah kategori</h3>
              <p className="mt-1 text-xs leading-relaxed text-muted">
                Kategori baru langsung muncul di pohon. Kode jalur dipakai untuk izin,
                jadi biarkan kosong bila tidak yakin.
              </p>
            </div>
            <label className="block text-[11px] text-muted">Nama tampilan
              <input
                autoFocus
                value={baru.nama}
                onChange={(e) => setBaru({ ...baru, nama: e.target.value })}
                placeholder="mis. SPK & Pesanan Unit"
                className="mt-1 w-full rounded-md border border-hairline px-2.5 py-2 text-sm"
              />
            </label>
            <label className="block text-[11px] text-muted">Kode jalur (opsional)
              <input
                value={baru.kode}
                onChange={(e) => setBaru({ ...baru, kode: e.target.value })}
                placeholder="unit/spk-unit"
                className="mt-1 w-full rounded-md border border-hairline px-2.5 py-2 font-mono text-xs"
              />
            </label>
            <p className="font-mono text-[11px] text-muted">Kode tersimpan: {baru.kode.trim() || usulkanKode(baru.nama)}</p>
            <div className="text-[11px] text-muted">
              <span className="mb-1 block">Induk</span>
              <PemilihData
                label="Induk"
                judul="Pilih kategori induk"
                nilai={baru.parent || '__akar__'}
                cadangan="(akar)"
                pilihan={[
                  { value: '__akar__', label: '(akar)', keterangan: 'kategori tingkat teratas' },
                  ...datar.map((node) => ({
                    value: String(node.id),
                    label: `${'· '.repeat(node.depth)}${node.nama}`,
                    hint: node.kode,
                  })),
                ]}
                onPilih={(nilai) => setBaru((sebelum) => ({ ...sebelum, parent: nilai === '__akar__' ? '' : nilai }))}
                cariPlaceholder="Cari nama atau kode kategori"
                kelasTombol="w-full"
              />
            </div>
            <div className="flex items-center justify-end gap-2 border-t border-hairline pt-3">
              <button type="button" onClick={tutupTambah} className="rounded-md border border-hairline px-3 py-2 text-xs hover:bg-surface-soft">Batal</button>
              <button
                type="submit"
                disabled={sibuk || !baru.nama.trim()}
                className={`inline-flex items-center justify-center gap-2 rounded-md px-3 py-2 text-xs font-semibold ${sibuk || !baru.nama.trim() ? 'cursor-not-allowed border border-hairline bg-surface-soft text-muted' : 'bg-primary text-white hover:bg-primary/90'}`}
              >
                <Plus size={13} aria-hidden="true" /> Tambah
              </button>
            </div>
          </form>
        )}
      </ModalFrame>
      <ModalFrame
        open={Boolean(ubah)}
        onClose={() => setUbah(null)}
        sibuk={sibuk}
        labelId="judul-ubah-kategori"
        panelClassName="max-w-sm"
      >
        <div className="w-full rounded-lg bg-white p-4 shadow-lg">
          <h3 id="judul-ubah-kategori" className="text-sm font-semibold text-ink">Ubah nama kategori</h3>
          <label className="mt-3 block text-[11px] text-muted">Nama tampilan
            <input autoFocus value={ubah?.nama || ''} onChange={(e) => setUbah({ ...ubah, nama: e.target.value })} onKeyDown={(e) => { if (e.key === 'Enter') simpanUbah(); }} className="mt-1 w-full rounded-md border border-hairline px-2.5 py-2 text-sm" />
          </label>
          <p className="mt-1 text-[11px] text-muted">Kode jalur tidak berubah agar izin yang sudah ada tetap valid.</p>
          <div className="mt-3 flex justify-end gap-2">
            <button type="button" onClick={() => setUbah(null)} className="rounded-md border border-hairline px-3 py-2 text-xs">Batal</button>
            <button type="button" onClick={simpanUbah} disabled={sibuk || !ubah?.nama.trim()} className="rounded-md bg-primary px-3 py-2 text-xs font-semibold text-white disabled:opacity-50">Simpan</button>
          </div>
        </div>
      </ModalFrame>
      {dialog}
    </div>
  );
}
