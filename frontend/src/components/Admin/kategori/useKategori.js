import { useCallback, useEffect, useState } from 'react';

import { api } from '../../../services/api';
import { pesanGalat } from '../../../utils/pesanGalat';

// Permintaan tab Kategori Akses. Fungsi di tingkat modul punya identitas tetap, jadi aman dipakai di dependensi effect.
const ambilKatalog = (sumberId, params) => api.getKategoriKatalog(sumberId, params);
const ambilObjekTerpetakan = (sumberId, params) => api.getKategoriObjek(sumberId, params);
const buatKategori = (payload) => api.createKategori(payload);
const ubahKategori = (id, payload) => api.updateKategori(id, payload);
const hapusKategoriDiServer = (id) => api.deleteKategori(id);
const petakanObjek = (sumberId, payload) => api.petakanObjek(sumberId, payload);
const lepasPemetaan = (sumberId, payload) => api.lepasPemetaan(sumberId, payload);
const ambilPratinjauAktivasi = (sumberId, cabang) => api.getPratinjauAktivasi(sumberId, cabang);
const setModeSumber = (sumberId, mode) => api.setModeSumber(sumberId, mode);

// Menambah `objek_subtree` (jumlah objek diri sendiri + seluruh turunan) pada tiap simpul pohon kategori.
function hitungSubtree(nodes) {
  return nodes.map((node) => {
    const anak = hitungSubtree(node.children || []);
    const total = (node.objek_jumlah || 0)
      + anak.reduce((jumlah, item) => jumlah + item.objek_subtree, 0);
    return { ...node, children: anak, objek_subtree: total };
  });
}

// Pohon kategori dan daftar sumber data beserta pemuatnya, ditambah permintaan tulis/baca lain tab ini.
// Juga memegang status muat awal (`memuat`, `galat`) dan `versi`: menaikkan versi memuat ulang pohon dan sumber
// (dan daftar objek di useDaftarObjek).
export default function useKategori() {
  const [pohon, setPohon] = useState([]);
  const [sumber, setSumber] = useState([]);
  const [memuat, setMemuat] = useState(true);
  const [galat, setGalat] = useState('');
  const [versi, setVersi] = useState(0);

  const muatKategori = useCallback(async () => {
    const data = await api.getKategori();
    setPohon(hitungSubtree(Array.isArray(data?.items) ? data.items : []));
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

  return {
    pohon, sumber, memuat, galat, versi, setVersi, muatKategori, muatSumber,
    ambilKatalog, ambilObjekTerpetakan, buatKategori, ubahKategori, hapusKategoriDiServer,
    petakanObjek, lepasPemetaan, ambilPratinjauAktivasi, setModeSumber,
  };
}
