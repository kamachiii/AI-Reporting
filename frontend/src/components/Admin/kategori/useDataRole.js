import { useCallback, useEffect, useRef, useState } from 'react';

import { pesanGalat } from '../../../utils/pesanGalat';

// Data tab Role Perusahaan: perusahaan, role, katalog kategori, cabang, dan hak (grant) role terpilih beserta
// status memuat/galatnya. `layanan` = hasil useRolePerusahaan (fungsi modul, identitasnya tetap).
// Urutan efek dan penjaga balapan `nomorGrant` dipindah apa adanya dari RolePerusahaanTab.
export default function useDataRole(layanan) {
  const { ambilPerusahaan, ambilRoles, ambilKatalogKategori, ambilCabang, ambilGrantRole } = layanan;
  const [perusahaan, setPerusahaan] = useState([]);
  const [company, setCompany] = useState('');
  const [roles, setRoles] = useState([]);
  const [role, setRole] = useState('');
  const [kategori, setKategori] = useState([]);
  const [cabang, setCabang] = useState([]);
  const [branch, setBranch] = useState('');
  const [grant, setGrant] = useState(null);
  // Nomor urut permintaan grant: jawaban lama yang datang terlambat tidak
  // boleh menimpa role yang sedang dipilih.
  const nomorGrant = useRef(0);
  const [memuat, setMemuat] = useState(true);
  const [memuatGrant, setMemuatGrant] = useState(false);
  const [galat, setGalat] = useState('');
  const [galatGrant, setGalatGrant] = useState('');
  // Naik tiap pengguna mencoba lagi sesudah galat muat: menjalankan ulang pemuatan awal lewat efek di bawah.
  const [percobaan, setPercobaan] = useState(0);

  const muatPerusahaan = useCallback(async () => {
    const items = await ambilPerusahaan();
    setPerusahaan(items);
    setCompany((sekarang) => (items.some((i) => i.code === sekarang) ? sekarang : items[0]?.code || ''));
  }, [ambilPerusahaan]);

  const muatRoles = useCallback(async (kode) => {
    if (!kode) return;
    const items = await ambilRoles(kode);
    setRoles(items);
    setRole((sekarang) => (items.some((i) => i.role === sekarang) ? sekarang : items[0]?.role || ''));
  }, [ambilRoles]);

  const muatKatalog = useCallback(async () => {
    setKategori(await ambilKatalogKategori());
  }, [ambilKatalogKategori]);

  const muatCabang = useCallback(async (kode) => {
    if (!kode) return;
    const items = await ambilCabang(kode);
    setCabang(items);
    // Cabang terpilih bertahan saat daftar dimuat ulang; hanya dikosongkan bila sudah tidak ada di daftar baru
    // (mis. ganti perusahaan).
    setBranch((sekarang) => (items.some((i) => i.code === sekarang) ? sekarang : ''));
  }, [ambilCabang]);

  // Permintaan yang datang belakangan harus menang, supaya klik cepat antar-role tidak ditimpa
  // jawaban yang lebih lambat. Tidak mengubah state sebelum await; pengosongan dilakukan pemanggil.
  const ambilGrant = useCallback(async (kode, namaRole) => {
    if (!kode || !namaRole) return;
    const urut = (nomorGrant.current += 1);
    try {
      const hasil = await ambilGrantRole(namaRole, kode);
      if (nomorGrant.current === urut) setGrant(hasil);
    } catch (error) {
      if (nomorGrant.current === urut) {
        setGalatGrant(pesanGalat(error, 'Pemberian kategori gagal dimuat.'));
      }
    } finally {
      if (nomorGrant.current === urut) setMemuatGrant(false);
    }
  }, [ambilGrantRole]);

  // Muat ulang manual: grant role sebelumnya tidak boleh dipakai selama permintaan berjalan,
  // karena angka "efektif" akan menampilkan milik role lama.
  const muatGrant = useCallback((kode, namaRole) => {
    if (!kode || !namaRole) return Promise.resolve();
    setGrant(null);
    setMemuatGrant(true);
    setGalatGrant('');
    return ambilGrant(kode, namaRole);
  }, [ambilGrant]);

  useEffect(() => {
    let batal = false;
    (async () => {
      setMemuat(true);
      setGalat('');
      try {
        await Promise.all([muatPerusahaan(), muatKatalog()]);
      } catch (error) {
        if (!batal) setGalat(pesanGalat(error, 'Data perusahaan gagal dimuat.'));
      } finally {
        if (!batal) setMemuat(false);
      }
    })();
    return () => { batal = true; };
  }, [muatPerusahaan, muatKatalog, percobaan]);

  useEffect(() => {
    if (!company) return undefined;
    let batal = false;
    (async () => {
      try {
        await Promise.all([muatRoles(company), muatCabang(company)]);
      } catch (error) {
        if (!batal) setGalat(pesanGalat(error, 'Role perusahaan gagal dimuat.'));
      }
    })();
    return () => { batal = true; };
  }, [company, muatRoles, muatCabang, percobaan]);

  // Perusahaan lain punya daftar cabang sendiri (kode yang sama bisa muncul di dua perusahaan), jadi pilihan cabang
  // dikosongkan saat perusahaan berganti, bukan menunggu daftar cabang baru.
  const [companyLama, setCompanyLama] = useState(company);
  if (companyLama !== company) {
    setCompanyLama(company);
    setBranch('');
  }

  // Coba lagi sesudah galat muat: kembali ke kerangka memuat dan memuat ulang perusahaan, katalog, role, dan cabang.
  const muatUlangAwal = useCallback(() => setPercobaan((n) => n + 1), []);

  // Ganti perusahaan/role: kosongkan grant lama saat render (bukan lewat effect) lalu ambil yang baru.
  const kunciGrant = `${company}\u0000${role}`;
  const [kunciGrantLama, setKunciGrantLama] = useState(kunciGrant);
  if (kunciGrantLama !== kunciGrant) {
    setKunciGrantLama(kunciGrant);
    setGrant(null);
    setMemuatGrant(Boolean(company && role));
    setGalatGrant('');
  }
  useEffect(() => {
    (async () => { await ambilGrant(company, role); })();
  }, [company, role, ambilGrant]);

  return {
    perusahaan, company, setCompany, roles, role, setRole, kategori, cabang, branch, setBranch, grant,
    memuat, memuatGrant, galat, galatGrant,
    muatUlangAwal, muatRoles, muatKatalog, muatCabang, muatGrant,
  };
}
