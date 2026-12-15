import { useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';

import useDebounce from '../../../hooks/useDebounce';
import useTerakhir from '../../../hooks/useTerakhir';
import { pesanGalat } from '../../../utils/pesanGalat';
import {
  keadaanAwalDariUrl, kunciFilter, paramKatalog, paramTerpetakan, paramUrl, saringanKategori, subTabPembuka,
} from '../../../utils/kategoriAkses';

// Detail satu sumber data di tab Kategori Akses: sumber yang dibuka, tab (katalog/terpetakan), saringan, halaman,
// objek yang dicentang, dan pemuatan daftarnya. Keadaan dicerminkan ke query string (?sumber=&sub=&hal=).
// Dipindah apa adanya dari KategoriTab: kunci reset render-time `kunciFilter` dan penjaga `batal` dipertahankan.
// `sumber` = daftar sumber dari useKategori; `versi` naik => daftar dimuat ulang.
export default function useDaftarObjek({ sumber, versi, ambilKatalog, ambilObjekTerpetakan }) {
  const [searchParams, setSearchParams] = useSearchParams();
  const [sumberId, setSumberId] = useState(() => keadaanAwalDariUrl(searchParams).sumberId);
  const [katalog, setKatalog] = useState(null);
  const [terpetakan, setTerpetakan] = useState(null);
  const [subTab, setSubTab] = useState(() => keadaanAwalDariUrl(searchParams).subTab);
  const [cari, setCari] = useState('');
  const cariDebounce = useDebounce(cari, 350);
  const [hanyaBelum, setHanyaBelum] = useState(true);
  const [tipe, setTipe] = useState('');
  const [offset, setOffset] = useState(() => keadaanAwalDariUrl(searchParams).offset);
  const [dipilih, setDipilih] = useState(() => new Map());
  const [kategoriFilter, setKategoriFilter] = useState(null);
  const [undoLepas, setUndoLepas] = useState(null);
  const [memuatPanel, setMemuatPanel] = useState(false);
  const [galatPanel, setGalatPanel] = useState('');

  const sumberAktif = sumber.find((s) => String(s.id) === String(sumberId)) || null;
  // Panel detail sumber dirender di dalam modal yang menahan isinya selama animasi keluar.
  const sumberTertahan = useTerakhir(sumberAktif);

  useEffect(() => {
    setSearchParams(paramUrl({ sumberId, subTab, offset }), { replace: true });
  }, [sumberId, subTab, offset, setSearchParams]);

  const kunci = kunciFilter({ sumberId, hanyaBelum, tipe, cariDebounce, subTab, kategoriFilter });
  const [kunciFilterLama, setKunciFilterLama] = useState(kunci);
  if (kunciFilterLama !== kunci) {
    setKunciFilterLama(kunci);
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
          const data = await ambilKatalog(sumberId, paramKatalog({ offset, hanyaBelum, cari: cariDebounce, tipe }));
          if (!batal) setKatalog(data);
        } else {
          const data = await ambilObjekTerpetakan(sumberId, paramTerpetakan({ offset, cari: cariDebounce, kategoriFilter }));
          if (!batal) setTerpetakan(data);
        }
      } catch (error) {
        if (!batal) setGalatPanel(pesanGalat(error, 'Daftar objek gagal dimuat.'));
      } finally {
        if (!batal) setMemuatPanel(false);
      }
    })();
    return () => { batal = true; };
  }, [sumberId, subTab, offset, hanyaBelum, tipe, cariDebounce, kategoriFilter, versi, ambilKatalog, ambilObjekTerpetakan]);

  // Detail sumber dibuka di tab yang berguna: sumber yang masih punya objek tanpa kategori langsung
  // menampilkan objek itu; sumber yang sudah tuntas menampilkan objek yang sudah berkategori.
  const bukaPemetaan = (item) => {
    setSumberId(String(item.id));
    setKategoriFilter(null);
    setHanyaBelum(true);
    setSubTab(subTabPembuka(item));
    setOffset(0);
  };

  const gantiSumber = (id) => {
    const item = sumber.find((s) => String(s.id) === String(id));
    if (!item) return;
    setKatalog(null);
    setTerpetakan(null);
    bukaPemetaan(item);
  };

  const tutupPemetaan = () => {
    setSumberId('');
    setKatalog(null);
    setTerpetakan(null);
    setKategoriFilter(null);
  };

  const lihatObjekKategori = (node) => {
    const asal = sumberAktif || sumber.find((s) => s.mode === 'kategori') || sumber[0];
    if (!asal) return;
    setSumberId(String(asal.id));
    setKategoriFilter(saringanKategori(node));
    setSubTab('terpetakan');
    setOffset(0);
  };

  return {
    sumberId, sumberAktif, sumberTertahan, katalog, terpetakan, subTab, setSubTab, cari, setCari, cariDebounce,
    hanyaBelum, setHanyaBelum, tipe, setTipe, offset, setOffset, dipilih, setDipilih,
    kategoriFilter, setKategoriFilter, undoLepas, setUndoLepas, memuatPanel, galatPanel,
    bukaPemetaan, gantiSumber, tutupPemetaan, lihatObjekKategori,
  };
}
