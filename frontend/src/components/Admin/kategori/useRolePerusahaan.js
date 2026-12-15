import { api } from '../../../services/api';

// Permintaan tab Role Perusahaan. Fungsi di tingkat modul punya identitas tetap, jadi aman dipakai di dependensi
// useCallback/useEffect. Komponen yang memegang state dan urutan muat; di sini hanya memanggil backend.
const daftarItem = (data) => (Array.isArray(data?.items) ? data.items : []);

const ambilPerusahaan = async () => daftarItem(await api.getPerusahaanRingkasan());
const ambilRoles = async (kode) => daftarItem(await api.getPerusahaanRoles(kode));
const ambilKatalogKategori = async () => daftarItem(await api.getKatalogKategori());
const ambilCabang = async (kode) => daftarItem(await api.getPerusahaanCabang(kode));
const ambilGrantRole = (namaRole, kode) => api.getRoleKategori(namaRole, kode);
const ambilCakupanRole = (role) => api.getRoleCakupan(role);
const simpanCakupanRole = (role, cakupan) => api.updateRoleCakupan(role, cakupan);
const simpanGrantRole = (role, payload) => api.setRoleKategori(role, payload);
const buatRolePerusahaan = (payload) => api.buatRolePerusahaan(payload);

export default function useRolePerusahaan() {
  return {
    ambilPerusahaan, ambilRoles, ambilKatalogKategori, ambilCabang,
    ambilGrantRole, ambilCakupanRole, simpanCakupanRole, simpanGrantRole, buatRolePerusahaan,
  };
}
