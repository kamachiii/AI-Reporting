import { useEffect, useState } from 'react';

import { notify } from '../../../utils/notification';
import { pesanGalat } from '../../../utils/pesanGalat';
import { badanBuatRole, badanSimpanHak, susunKonfirmasi } from '../../../utils/rolePerusahaan';
import useKonfirmasi from '../../../hooks/useKonfirmasi';
import useTerakhir from '../../../hooks/useTerakhir';
import ResourceError from '../common/ResourceError';
import { TINGKAT, tingkatAdmin } from '../../../utils/aksesAdmin';
import RolePerusahaanDaftar from './RolePerusahaanDaftar';
import RolePerusahaanHakPanel from './RolePerusahaanHakPanel';
import RolePerusahaanSimpanModal from './RolePerusahaanSimpanModal';
import RolePerusahaanBuatModal from './RolePerusahaanBuatModal';
import RolePerusahaanSetelanModal from './RolePerusahaanSetelanModal';
import RolePerusahaanPanduan from './RolePerusahaanPanduan';
import RolePerusahaanBilah from './RolePerusahaanBilah';
import buatRenderSimpul from './RolePerusahaanSimpul';
import Kartu from '../../ui/Kartu';
import { KerangkaRolePerusahaan } from '../common/KerangkaAdmin';
import useRolePerusahaan from './useRolePerusahaan';
import useDataRole from './useDataRole';
import useHakKategori from './useHakKategori';
import useBatasKartu from './useBatasKartu';
import useSetelanRole from './useSetelanRole';

export default function RolePerusahaanTab({ user, onNavigationStateChange }) {
  // Setelan role (cakupan cabang pengguna dan kolom yang selalu ditutup)
  // berlaku lintas perusahaan dan hanya admin sistem yang boleh mengubahnya.
  const adminSistem = tingkatAdmin(user) === TINGKAT.SISTEM;
  const { tanya, dialog } = useKonfirmasi();
  const layanan = useRolePerusahaan();
  const { simpanGrantRole, buatRolePerusahaan } = layanan;
  const {
    perusahaan, company, setCompany, roles, role, setRole, kategori, cabang, branch, setBranch, grant,
    memuat, memuatGrant, galat, galatGrant,
    muatUlangAwal, muatRoles, muatKatalog, muatCabang, muatGrant,
  } = useDataRole(layanan);
  const [sibuk, setSibuk] = useState(false);
  const [konfirmasi, setKonfirmasi] = useState(null);
  // ModalFrame menahan elemennya selama animasi keluar, jadi isinya dirender
  // sekali lagi SESUDAH `setKonfirmasi(null)`. Nilai terakhir ditahan di sini
  // supaya panel memudar dengan isi yang utuh, bukan melempar karena null.
  const tampil = useTerakhir(konfirmasi);
  const [form, setForm] = useState({ role: '', label: '', description: '' });
  const [buatTerbuka, setBuatTerbuka] = useState(false);
  const setelan = useSetelanRole({ role, layanan });
  const hak = useHakKategori({ kategori, grant, branch, tanya });
  const { kartuRef, daftarRef, batasKartu } = useBatasKartu({
    memuat, memuatGrant, jumlahPerusahaan: perusahaan.length, branch,
  });
  const {
    dipilih, setDipilih, ditolak, setDitolak, awal, awalTolak, kotor, efektif, simpanIds, efektifCabang,
  } = hak;
  const roleAktif = roles.find((item) => item.role === role) || null;

  // Lapor ke penjaga navigasi panel. Penjaga di dalam layar ini hanya menahan
  // ganti role/cakupan; klik menu samping melepas komponennya tanpa bertanya.
  useEffect(() => {
    if (!onNavigationStateChange) return;
    onNavigationStateChange({ dirty: kotor, busy: sibuk });
  }, [kotor, sibuk, onNavigationStateChange]);

  const pindahScope = async (aksi) => {
    if (kotor) {
      const ya = await tanya({
        judul: 'Perubahan belum disimpan',
        pesan: 'Perubahan kategori pada role ini belum disimpan.'
          + ' Pindah ke tampilan lain dan buang perubahan tersebut?',
        teksYa: 'Buang perubahan',
      });
      if (!ya) return;
    }
    aksi();
  };

  // Di layar sempit editor hak ada di bawah daftar role; sesudah memilih role, bawa pengguna ke sana.
  const pilihRole = (nilai) => {
    setRole(nilai);
    if (!window.matchMedia('(max-width: 1023px)').matches) return;
    const gerak = window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth';
    setTimeout(() => kartuRef.current?.scrollIntoView({ behavior: gerak, block: 'start' }), 50);
  };

  const mintaSimpan = () => {
    if (!company || !role || !kotor) return;
    setKonfirmasi(susunKonfirmasi({
      kategori, branch, awal, awalTolak, ditolak, simpanIds, efektif, efektifCabang,
    }));
  };

  const simpan = async () => {
    if (!konfirmasi) return;
    setSibuk(true);
    try {
      const hasil = await simpanGrantRole(role, badanSimpanHak({ company, branch, konfirmasi }));
      setKonfirmasi(null);
      await Promise.all([muatGrant(company, role), muatRoles(company)]);
      notify.success('Hak kategori role disimpan.');
      for (const pesan of hasil?.peringatan || []) notify.warning(pesan, { duration: 6000 });
    } catch (error) {
      notify.error(pesanGalat(error, 'Hak kategori gagal disimpan.'));
    } finally {
      setSibuk(false);
    }
  };

  // Muat ulang manual: ditunggu dan galatnya dilaporkan, bukan dibiarkan jadi penolakan yang tak tertangkap.
  const muatUlang = async () => {
    setSibuk(true);
    try {
      await Promise.all([muatRoles(company), muatCabang(company), muatKatalog(), muatGrant(company, role)]);
    } catch (error) {
      notify.error(pesanGalat(error, 'Data gagal dimuat ulang.'));
    } finally {
      setSibuk(false);
    }
  };

  const buatRole = async (event) => {
    event.preventDefault();
    if (!form.role.trim() || !form.label.trim()) return;
    setSibuk(true);
    try {
      const hasil = await buatRolePerusahaan(badanBuatRole(company, form));
      setForm({ role: '', label: '', description: '' });
      setBuatTerbuka(false);
      await muatRoles(company);
      if (hasil?.role) setRole(hasil.role);
      notify.success('Role perusahaan dibuat.');
    } catch (error) {
      notify.error(pesanGalat(error, 'Role gagal dibuat.'));
    } finally {
      setSibuk(false);
    }
  };

  if (memuat) return <KerangkaRolePerusahaan />;
  if (galat) return <ResourceError title="Panel perusahaan belum bisa dimuat" description={galat} onRetry={muatUlangAwal} busy={sibuk} />;

  if (!perusahaan.length) {
    return <Kartu as="p" className="p-4 text-sm text-muted">Akun ini belum ditugaskan sebagai admin perusahaan mana pun.</Kartu>;
  }

  const cabangKhusus = Object.entries(grant?.per_cabang || {});
  const renderKategoriNode = buatRenderSimpul({
    ditolak, lipat: hak.lipat, branch, jumlahTurunan: hak.jumlahTurunan, statusNode: hak.statusNode,
    jumlahTerpilih: hak.jumlahTerpilih, toggleLipat: hak.toggleLipat, toggleNode: hak.toggleNode,
    toggleTolak: hak.toggleTolak,
  });

  return (
    <div className="space-y-6">
      <RolePerusahaanPanduan adminSistem={adminSistem} jumlahKategori={hak.datarKategori.length} jumlahRole={roles.length} />

      <RolePerusahaanBilah
        perusahaan={perusahaan} company={company} jumlahRole={roles.length} jumlahCabang={cabang.length} sibuk={sibuk}
        onPilihPerusahaan={(nilai) => pindahScope(() => setCompany(nilai))}
        onBuatRole={() => setBuatTerbuka(true)}
        onMuatUlang={muatUlang}
      />

      {/* Daftar role cukup sempit; sisa lebar untuk pohon hak kategori yang memuat nama, kode, dan hitungan. */}
      <div className="grid gap-4 lg:grid-cols-[16rem_minmax(0,1fr)] lg:items-stretch xl:grid-cols-[18rem_minmax(0,1fr)]">
        <RolePerusahaanDaftar efektifLayar={efektif} batasKartu={batasKartu} roles={roles} kategori={kategori} role={role} kotor={kotor} branch={branch} totalDipilih={hak.totalDipilih} pindahScope={pindahScope} setRole={pilihRole} />

        <RolePerusahaanHakPanel kategori={kategori} efektifLayar={branch ? efektifCabang : efektif} kartuRef={kartuRef} batasKartu={batasKartu} roleAktif={roleAktif} role={role} adminSistem={adminSistem} bukaSetelan={setelan.bukaSetelan} branch={branch} cabang={cabang} pindahScope={pindahScope} setBranch={setBranch} cabangKhusus={cabangKhusus} totalEfektif={hak.totalEfektif} cari={hak.cari} setCari={hak.setCari} setHanyaDiberikan={hak.setHanyaDiberikan} hanyaDiberikan={hak.hanyaDiberikan} dipilih={dipilih} tampilKategori={hak.tampilKategori} datarKategori={hak.datarKategori} hasilCari={hak.hasilCari} pilihSemuaHasil={hak.pilihSemuaHasil} kosongkanHasil={hak.kosongkanHasil} galatGrant={galatGrant} muatGrant={muatGrant} company={company} daftarRef={daftarRef} memuatGrant={memuatGrant} renderKategoriNode={renderKategoriNode} kotor={kotor} setDipilih={setDipilih} awal={awal} setDitolak={setDitolak} awalTolak={awalTolak} mintaSimpan={mintaSimpan} sibuk={sibuk} />
      </div>

      <RolePerusahaanSimpanModal konfirmasi={konfirmasi} setKonfirmasi={setKonfirmasi} sibuk={sibuk} tampil={tampil} role={role} company={company} branch={branch} cabangKhusus={cabangKhusus} simpan={simpan} />

      <RolePerusahaanBuatModal buatTerbuka={buatTerbuka} setBuatTerbuka={setBuatTerbuka} sibuk={sibuk} buatRole={buatRole} form={form} setForm={setForm} />

      <RolePerusahaanSetelanModal kategoriBelumDisimpan={kotor} setelanTerbuka={setelan.setelanTerbuka} setSetelanTerbuka={setelan.setSetelanTerbuka} sibukSetelan={setelan.sibukSetelan} roleAktif={roleAktif} role={role} galatSetelan={setelan.galatSetelan} memuatSetelan={setelan.memuatSetelan} cakupan={setelan.cakupan} setCakupan={setelan.setCakupan} simpanSetelan={setelan.simpanSetelan} cakupanAwal={setelan.cakupanAwal} />
      {dialog}
    </div>
  );
}
