import { useCallback, useEffect, useRef, useState } from 'react';

import { api } from '../../../services/api';
import { notify } from '../../../utils/notification';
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
// (dan daftar objek di useDaftarObjek). `memuat` dan `galat` hanya untuk muat pertama yang belum pernah berhasil:
// muat ulang sesudahnya menahan isi yang sudah tampil (`menyegarkan` menandai prosesnya) dan melaporkan galat
// lewat notifikasi, supaya modal yang sedang terbuka tidak terbongkar.
export default function useKategori() {
  const [pohon, setPohon] = useState([]);
  const [sumber, setSumber] = useState([]);
  const [memuat, setMemuat] = useState(true);
  const [galat, setGalat] = useState('');
  const [menyegarkan, setMenyegarkan] = useState(false);
  const [versi, setVersi] = useState(0);
  const pernahMuat = useRef(false);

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
      const muatAwal = !pernahMuat.current;
      if (muatAwal) {
        setMemuat(true);
        setGalat('');
      } else {
        setMenyegarkan(true);
      }
      try {
        await Promise.all([muatKategori(), muatSumber()]);
        pernahMuat.current = true;
      } catch (error) {
        if (batal) return;
        if (muatAwal) setGalat(pesanGalat(error, 'Katalog kategori gagal dimuat.'));
        else notify.error(pesanGalat(error, 'Katalog kategori gagal dimuat ulang.'));
      } finally {
        if (!batal) {
          setMemuat(false);
          setMenyegarkan(false);
        }
      }
    })();
    return () => { batal = true; };
  }, [muatKategori, muatSumber, versi]);

  return {
    pohon, sumber, memuat, menyegarkan, galat, versi, setVersi, muatKategori, muatSumber,
    ambilKatalog, ambilObjekTerpetakan, buatKategori, ubahKategori, hapusKategoriDiServer,
    petakanObjek, lepasPemetaan, ambilPratinjauAktivasi, setModeSumber,
  };
}
