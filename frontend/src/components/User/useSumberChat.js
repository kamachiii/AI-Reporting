import { useCallback, useState } from 'react';
import useCabangChat from './useCabangChat';
import { bacaCabangChat, cabangAktifChat, kodeCabangChat, simpanCabangChat } from '../../utils/cabangChat';

/**
 * Sumber data (cabang) aktif untuk chat: daftar dari server (`useCabangChat`), pilihan tersimpan di localStorage,
 * dan cabang yang akhirnya dipakai. `gantiCabang` menyimpan pilihan baru. `branchCode` kosong berarti belum ada
 * cabang untuk akun ini; `cabangMemuat` true selama daftar server belum selesai untuk pengguna ini.
 */
export default function useSumberChat(user, userKey) {
  const { cabangServer, daftarSelesaiUntuk } = useCabangChat(userKey);
  const [cabangDipilih, setCabangDipilih] = useState(() => bacaCabangChat(localStorage, userKey));
  const kodeTersedia = kodeCabangChat(user, cabangServer);
  const { kode: branchCode, memuat: cabangMemuat } = cabangAktifChat({
    user, daftarServer: cabangServer, daftarSelesai: daftarSelesaiUntuk === userKey, tersimpan: cabangDipilih,
  });
  const infoCabang = (cabangServer || []).find(c => c.code === branchCode) || null;
  const gantiCabang = useCallback(kode => {
    setCabangDipilih(kode);
    simpanCabangChat(localStorage, userKey, kode);
  }, [userKey]);
  return { cabangServer, kodeTersedia, branchCode, cabangMemuat, infoCabang, gantiCabang };
}
