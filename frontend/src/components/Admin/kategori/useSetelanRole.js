import { useState } from 'react';

import { notify } from '../../../utils/notification';
import { pesanGalat } from '../../../utils/pesanGalat';
import { cakupanDariServer } from '../../../utils/rolePerusahaan';

// Setelan role (cakupan cabang pengguna dan kolom yang selalu ditutup) untuk modal "Setelan role".
// Dipindah apa adanya dari RolePerusahaanTab. `layanan` = hasil useRolePerusahaan.
export default function useSetelanRole({ role, layanan }) {
  const { ambilCakupanRole, simpanCakupanRole } = layanan;
  const [setelanTerbuka, setSetelanTerbuka] = useState(false);
  const [cakupan, setCakupan] = useState({ allowed_branches_mode: 'own', denied_columns: [] });
  const [cakupanAwal, setCakupanAwal] = useState(null);
  const [memuatSetelan, setMemuatSetelan] = useState(false);
  const [sibukSetelan, setSibukSetelan] = useState(false);
  const [galatSetelan, setGalatSetelan] = useState('');

  const bukaSetelan = async () => {
    if (!role) return;
    setSetelanTerbuka(true);
    setMemuatSetelan(true);
    setGalatSetelan('');
    try {
      const isi = cakupanDariServer(await ambilCakupanRole(role));
      setCakupan(isi);
      setCakupanAwal(isi);
    } catch (error) {
      setGalatSetelan(pesanGalat(error, 'Setelan role gagal dimuat.'));
    } finally {
      setMemuatSetelan(false);
    }
  };

  const simpanSetelan = async () => {
    if (!role) return;
    setSibukSetelan(true);
    try {
      await simpanCakupanRole(role, cakupan);
      setCakupanAwal(cakupan);
      notify.success('Setelan role tersimpan.');
      setSetelanTerbuka(false);
    } catch (error) {
      notify.error(pesanGalat(error, 'Setelan role gagal disimpan.'));
    } finally {
      setSibukSetelan(false);
    }
  };

  return {
    setelanTerbuka, setSetelanTerbuka, cakupan, setCakupan, cakupanAwal,
    memuatSetelan, sibukSetelan, galatSetelan, bukaSetelan, simpanSetelan,
  };
}
