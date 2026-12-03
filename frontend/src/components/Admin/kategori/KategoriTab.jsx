import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { Loader2 } from 'lucide-react';

import { api } from '../../../services/api';
import { notify } from '../../../utils/notification';
import useDebounce from '../../../hooks/useDebounce';
import useKonfirmasi from '../../../hooks/useKonfirmasi';
import { formatAngka, saringPohon } from '../../../utils/kategoriIzin';
import ResourceError from '../common/ResourceError';

import KategoriKatalog from './KategoriKatalog';
import KategoriSumberData from './KategoriSumberData';
import KategoriPratinjauAktivasi from './KategoriPratinjauAktivasi';
import KategoriPemetaanPanel from './KategoriPemetaanPanel';
import KategoriTambahModal from './KategoriTambahModal';
import KategoriUbahModal from './KategoriUbahModal';

function ratakan(nodes, depth = 0) {
  return nodes.flatMap((node) => [
    { ...node, depth },
    ...ratakan(node.children || [], depth + 1),
  ]);
}

function pesanGalat(error, bawaan) {
  return error?.response?.data?.detail || bawaan;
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
  const [cabangPratinjau, setCabangPratinjau] = useState('');
  const [sumberAktivasi, setSumberAktivasi] = useState(null);
  const [setujuAktivasi, setSetujuAktivasi] = useState(false);
  const [bukaSemuaPratinjau, setBukaSemuaPratinjau] = useState(false);
  const [bukaSumber, setBukaSumber] = useState(false);
  const panelRef = useRef(null);

  const datar = useMemo(() => ratakan(pohon), [pohon]);
  const pohonTampil = useMemo(() => saringPohon(pohon, cariPohon), [pohon, cariPohon]);
  const sumberAktif = sumber.find((s) => String(s.id) === String(sumberId)) || null;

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
      <KategoriKatalog bukaTambah={bukaTambah} segarkan={segarkan} sibuk={sibuk} cariPohon={cariPohon} setCariPohon={setCariPohon} pohonTampil={pohonTampil} pohon={pohon} setUbah={setUbah} hapusKategori={hapusKategori} tambahSub={tambahSub} sumberId={sumberId} lihatObjekKategori={lihatObjekKategori} />

      <KategoriSumberData setBukaSumber={setBukaSumber} bukaSumber={bukaSumber} sumber={sumber} bukaPemetaan={bukaPemetaan} sibuk={sibuk} ubahMode={ubahMode} mintaAktivasi={mintaAktivasi} />

      {sumberAktivasi && pratinjau && (
        <KategoriPratinjauAktivasi sumberAktivasi={sumberAktivasi} cabangPratinjau={cabangPratinjau} sibuk={sibuk} pratinjau={pratinjau} gantiCabangPratinjau={gantiCabangPratinjau} setPratinjau={setPratinjau} setSumberAktivasi={setSumberAktivasi} setSetujuAktivasi={setSetujuAktivasi} setCabangPratinjau={setCabangPratinjau} setBukaSemuaPratinjau={setBukaSemuaPratinjau} bukaSemuaPratinjau={bukaSemuaPratinjau} unduhPratinjau={unduhPratinjau} setujuAktivasi={setujuAktivasi} ubahMode={ubahMode} />
      )}

      {sumberAktif && (
        <KategoriPemetaanPanel panelRef={panelRef} sumberAktif={sumberAktif} setSubTab={setSubTab} setKategoriFilter={setKategoriFilter} subTab={subTab} setSumberId={setSumberId} setKatalog={setKatalog} setTerpetakan={setTerpetakan} kategoriFilter={kategoriFilter} cari={cari} setCari={setCari} tipe={tipe} setTipe={setTipe} hanyaBelum={hanyaBelum} setHanyaBelum={setHanyaBelum} pilihSemuaFilter={pilihSemuaFilter} memilihSemua={memilihSemua} katalog={katalog} memuatPanel={memuatPanel} galatPanel={galatPanel} setVersi={setVersi} semuaHalamanDipilih={semuaHalamanDipilih} setDipilih={setDipilih} barisKatalog={barisKatalog} kunciObjek={kunciObjek} dipilih={dipilih} cariDebounce={cariDebounce} barisTerpetakan={barisTerpetakan} sibuk={sibuk} lepas={lepas} undoLepas={undoLepas} urungkanLepas={urungkanLepas} setUndoLepas={setUndoLepas} tujuan={tujuan} setTujuan={setTujuan} datar={datar} petakan={petakan} terpetakan={terpetakan} offset={offset} setOffset={setOffset} totalHalaman={totalHalaman} />
      )}

      <KategoriTambahModal tambahTerbuka={tambahTerbuka} tutupTambah={tutupTambah} sibuk={sibuk} tambahKategori={tambahKategori} baru={baru} setBaru={setBaru} datar={datar} />
      <KategoriUbahModal ubah={ubah} setUbah={setUbah} sibuk={sibuk} simpanUbah={simpanUbah} />
      {dialog}
    </div>
  );
}
