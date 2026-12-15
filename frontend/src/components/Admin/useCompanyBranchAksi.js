import { api } from '../../services/api';

// Aksi tulis halaman Perusahaan & Cabang (data dimuat oleh hooks/useCompanyBranchData). Objeknya tetap (modul).
const AKSI = {
  buatPerusahaan: (form) => api.createCompany(form),
  ubahPerusahaan: (kode, payload) => api.updateCompany(kode, payload),
  hapusPerusahaan: (kode) => api.deleteCompany(kode),
  buatCabang: (form) => api.createBranch(form),
  ubahCabang: (kode, form) => api.updateBranch(kode, form),
  hapusCabang: (kode) => api.deleteBranch(kode),
  ubahStatusCabang: (kode, aktif) => api.setBranchStatus(kode, aktif),
  ujiKoneksiTenant: (kodeCabang) => api.testTenantConnection(kodeCabang),
  ubahDbTenant: (kodeCabang, idKoneksi) => api.updateTenantDb(kodeCabang, idKoneksi),
  buatTenant: (payload) => api.createTenant(payload),
  hapusTenant: (kodeCabang) => api.deleteTenant(kodeCabang),
};

export default function useCompanyBranchAksi() {
  return AKSI;
}
