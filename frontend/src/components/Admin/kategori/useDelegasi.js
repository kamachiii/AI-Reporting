import { useCallback, useState } from 'react';

import { api } from '../../../services/api';

// Data dan aksi tab Delegasi: daftar admin sistem, admin perusahaan, pengguna, dan perusahaan. Komponen yang
// menentukan urutan (tutup modal, muat ulang, toast); hook ini hanya memegang data dan memanggil backend.
const angkatPlatform = (idPengguna) => api.angkatPlatformAdmin(idPengguna);
const cabutPlatform = (idPengguna) => api.cabutPlatformAdmin(idPengguna);
const angkatPerusahaan = (idPengguna, kodePerusahaan) => api.angkatCompanyAdmin(idPengguna, kodePerusahaan);
const cabutPerusahaan = (idPengguna, kodePerusahaan) => api.cabutCompanyAdmin(idPengguna, kodePerusahaan);

export default function useDelegasi() {
  const [platform, setPlatform] = useState([]);
  const [companyAdmins, setCompanyAdmins] = useState([]);
  const [users, setUsers] = useState([]);
  const [companies, setCompanies] = useState([]);

  const muat = useCallback(async () => {
    const [p, c, u, k] = await Promise.all([
      api.getPlatformAdmins(), api.getCompanyAdmins(), api.getUsers(), api.getCompanies(),
    ]);
    setPlatform(Array.isArray(p?.items) ? p.items.filter((row) => row.is_active !== false) : []);
    setCompanyAdmins(Array.isArray(c?.items) ? c.items : []);
    setUsers(Array.isArray(u) ? u : []);
    setCompanies(Array.isArray(k) ? k : []);
  }, []);

  return {
    platform, companyAdmins, users, companies, muat,
    angkatPlatform, cabutPlatform, angkatPerusahaan, cabutPerusahaan,
  };
}
