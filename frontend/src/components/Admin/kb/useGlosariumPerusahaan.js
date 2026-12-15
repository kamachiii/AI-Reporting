import { api } from '../../../services/api';

// Pemanggilan backend glosarium perusahaan. Fungsi bersifat tetap (tidak berubah antar render) dan melempar galat
// aslinya; penanganan galat dan status muat tetap di komponen karena bergantung pada pilihan perusahaan.
const muatPerusahaan = () => api.getCompanies();
const muatGlosarium = (company) => api.getGlosariumPerusahaan(company);
const simpanGlosarium = (company, draf) => api.saveGlosariumPerusahaan(company, draf);

export default function useGlosariumPerusahaan() {
  return { muatPerusahaan, muatGlosarium, simpanGlosarium };
}
