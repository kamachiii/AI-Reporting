import { useCallback } from 'react';

import { api } from '../../../services/api';
import { requireList } from '../../../utils/resourceStore';
import useResource from '../../../hooks/useResource';

// Array kosong bersama supaya turunan yang dihitung dengan useMemo tidak berubah identitas tiap render.
const KOSONG = [];

async function muatPerusahaan(signal) {
  const hasil = await api.getPerusahaanRingkasan(signal);
  return requireList(hasil?.items);
}

async function muatWilayah(company, signal) {
  if (!company) return { pengguna: [], cabang: [], roles: [] };
  const [pengguna, cabang, roles] = await Promise.all([
    api.getPerusahaanPengguna(company, signal),
    api.getPerusahaanCabang(company, signal),
    api.getPerusahaanRoles(company, signal).catch(() => ({ items: [] })),
  ]);
  return {
    pengguna: requireList(pengguna?.items),
    cabang: requireList(cabang?.items),
    roles: Array.isArray(roles?.items) ? roles.items : [],
  };
}

// Data dan aksi tab Pengguna per wilayah. `perusahaanPilih` adalah pilihan admin (kosong = perusahaan pertama).
// Mengembalikan perusahaan, perusahaan aktif (`company`), sumber data wilayahnya (pengguna, cabang, roles),
// `memuat`/`galat`/`muatUlang` gabungan kedua sumber,
// serta aksi simpan dan ubah status yang melempar galat apa adanya; komponen yang menampilkannya.
export default function usePenggunaWilayah(perusahaanPilih) {
  const sumberPerusahaan = useResource(muatPerusahaan);
  const perusahaan = sumberPerusahaan.data || KOSONG;
  const company = perusahaanPilih || perusahaan[0]?.code || '';

  const sumber = useResource(
    useCallback((signal) => muatWilayah(company, signal), [company]));

  const simpanPengguna = useCallback(async (payload, pengguna) => {
    if (pengguna) await api.ubahPenggunaWilayah(pengguna.id, payload);
    else await api.buatPenggunaWilayah(payload);
  }, []);

  const setStatusPengguna = useCallback((baris) => api.setStatusPenggunaWilayah(baris.id, {
    company_code: company, is_active: !baris.is_active,
  }), [company]);

  // Selama daftar perusahaan belum datang, `company` masih kosong dan `sumber` selesai seketika dengan daftar kosong;
  // itu bukan hasil sungguhan, jadi memuat dan galat dihitung dari kedua sumber.
  const memuat = sumberPerusahaan.loading || sumber.loading;
  const galatPerusahaan = sumberPerusahaan.data ? null : sumberPerusahaan.error;
  const galat = galatPerusahaan || (sumber.data ? null : sumber.error);
  const muatUlang = galatPerusahaan ? sumberPerusahaan.reload : sumber.reload;

  return { perusahaan, company, sumber, memuat, galat, muatUlang, simpanPengguna, setStatusPengguna };
}
