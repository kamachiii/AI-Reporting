import { useEffect, useMemo, useState } from 'react';
import { ShieldCheck } from 'lucide-react';

import { notify } from '../../../utils/notification';
import { pesanGalat } from '../../../utils/pesanGalat';
import useKonfirmasi from '../../../hooks/useKonfirmasi';
import {
  idPengguna, idSaya as idPenggunaSaya, kandidatPerusahaan as saringKandidatPerusahaan,
  kandidatPlatform as saringKandidatPlatform, kelompokPerPerusahaan, penggunaAktif as saringPenggunaAktif,
  perusahaanAktif as saringPerusahaanAktif,
} from '../../../utils/delegasi';
import ResourceError from '../common/ResourceError';
import TombolMuatUlang from '../common/TombolMuatUlang';
import { KerangkaDelegasi } from '../common/KerangkaAdmin';
import DelegasiPanelPlatform from './DelegasiPanelPlatform';
import DelegasiPanelPerusahaan from './DelegasiPanelPerusahaan';
import { ModalAngkatPlatform, ModalAngkatPerusahaan } from './DelegasiAngkatModal';
import useDelegasi from './useDelegasi';

export default function DelegasiTab({ user }) {
  // Pengangkatan/pencabutan admin platform hanya untuk akun admin utama.
  // Sembunyikan aksinya, jangan biarkan pengguna menekan tombol lalu kena 403.
  const root = user?.is_root_admin === true || user?.role === 'admin';
  const { tanya, dialog } = useKonfirmasi();
  const {
    platform, companyAdmins, users, companies, muat,
    angkatPlatform: kirimAngkatPlatform, cabutPlatform: kirimCabutPlatform,
    angkatPerusahaan: kirimAngkatPerusahaan, cabutPerusahaan: kirimCabutPerusahaan,
  } = useDelegasi();
  const [memuat, setMemuat] = useState(true);
  const [sibuk, setSibuk] = useState(false);
  const [galat, setGalat] = useState('');
  // Dua formulir terpisah: dulu satu state userId dipakai kedua bagian,
  // sehingga memilih pengguna di satu kartu diam-diam mengubah kartu lain.
  const [platformTerbuka, setPlatformTerbuka] = useState(false);
  const [companyTerbuka, setCompanyTerbuka] = useState(false);
  const [calonPlatform, setCalonPlatform] = useState('');
  const [calonUser, setCalonUser] = useState('');
  const [calonPerusahaan, setCalonPerusahaan] = useState('');

  useEffect(() => {
    let batal = false;
    (async () => {
      setMemuat(true);
      setGalat('');
      try {
        await muat();
      } catch (error) {
        if (!batal) setGalat(pesanGalat(error, 'Data delegasi gagal dimuat.'));
      } finally {
        if (!batal) setMemuat(false);
      }
    })();
    return () => { batal = true; };
  }, [muat]);

  const segarkan = async () => {
    setSibuk(true);
    setGalat('');
    try {
      await muat();
    } catch (error) {
      setGalat(pesanGalat(error, 'Data delegasi gagal dimuat.'));
    } finally {
      setSibuk(false);
    }
  };

  const penggunaAktif = useMemo(() => saringPenggunaAktif(users), [users]);
  const idPlatform = useMemo(() => idPengguna(platform), [platform]);
  const idAdminPerusahaan = useMemo(() => idPengguna(companyAdmins), [companyAdmins]);

  const kandidatPlatform = saringKandidatPlatform(penggunaAktif, idPlatform, idAdminPerusahaan);
  const kandidatPerusahaan = saringKandidatPerusahaan(penggunaAktif, idPlatform);
  const perusahaanAktif = saringPerusahaanAktif(companies);
  const idSaya = idPenggunaSaya(user);
  const perPerusahaan = useMemo(() => kelompokPerPerusahaan(companyAdmins), [companyAdmins]);

  const angkatPlatform = async () => {
    if (!calonPlatform) return;
    setSibuk(true);
    try {
      await kirimAngkatPlatform(Number(calonPlatform));
      setCalonPlatform('');
      setPlatformTerbuka(false);
      await muat();
      notify.success('Admin sistem ditambahkan.');
    } catch (error) {
      notify.error(pesanGalat(error, 'Gagal mengangkat admin sistem.'));
    } finally {
      setSibuk(false);
    }
  };

  const cabutPlatform = async (row) => {
    const ya = await tanya({
      judul: 'Cabut admin sistem',
      pesan: `"${row.username}" tidak akan bisa lagi membuka menu admin sistem.`
        + ' Penugasan perusahaannya, bila ada, tetap berlaku.',
      teksYa: 'Cabut akses',
    });
    if (!ya) return;
    setSibuk(true);
    try {
      await kirimCabutPlatform(row.user_id);
      await muat();
      notify.success('Akses admin sistem dicabut.');
    } catch (error) {
      notify.error(pesanGalat(error, 'Gagal mencabut admin sistem.'));
    } finally {
      setSibuk(false);
    }
  };

  const angkatCompany = async () => {
    if (!calonUser || !calonPerusahaan) return;
    setSibuk(true);
    try {
      await kirimAngkatPerusahaan(Number(calonUser), calonPerusahaan);
      setCalonUser('');
      setCalonPerusahaan('');
      setCompanyTerbuka(false);
      await muat();
      notify.success('Admin perusahaan ditambahkan.');
    } catch (error) {
      notify.error(pesanGalat(error, 'Gagal mengangkat admin perusahaan.'));
    } finally {
      setSibuk(false);
    }
  };

  const cabutCompany = async (row) => {
    const ya = await tanya({
      judul: 'Cabut admin perusahaan',
      pesan: `"${row.username}" tidak akan bisa lagi mengelola ${row.company_code}.`
        + ' Akun dan riwayat chat-nya tidak terhapus.',
      teksYa: 'Cabut wewenang',
    });
    if (!ya) return;
    setSibuk(true);
    try {
      await kirimCabutPerusahaan(row.user_id, row.company_code);
      await muat();
      notify.success('Wewenang admin perusahaan dicabut.');
    } catch (error) {
      notify.error(pesanGalat(error, 'Gagal mencabut admin perusahaan.'));
    } finally {
      setSibuk(false);
    }
  };

  if (memuat) {
    return (
      <KerangkaDelegasi />
    );
  }
  if (galat) {
    return <ResourceError title="Data delegasi belum bisa dimuat" description={galat} onRetry={segarkan} busy={sibuk} />;
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-col gap-2 sm:flex-row sm:items-stretch sm:justify-between">
        <div className="flex min-w-0 flex-1 items-start gap-2.5 rounded-md border border-hairline bg-surface-soft px-3 py-2.5 text-xs leading-relaxed text-muted">
          <ShieldCheck size={14} className="mt-0.5 shrink-0" aria-hidden="true" />
          <p>
            <span className="font-medium text-ink">Satu akun, satu tingkat.</span>{' '}
            Admin perusahaan yang juga diangkat sebagai admin sistem kehilangan batas
            perusahaannya, jadi pengangkatan rangkap ditolak. Cabut dulu tingkat lama.
          </p>
        </div>
        <TombolMuatUlang onClick={segarkan} sibuk={sibuk} className="shrink-0" />
      </div>

      <div className="grid items-start gap-4 xl:grid-cols-2">
        <DelegasiPanelPlatform
          platform={platform} root={root} adaKandidat={kandidatPlatform.length > 0} idSaya={idSaya} sibuk={sibuk}
          onAngkat={() => setPlatformTerbuka(true)} onCabut={cabutPlatform}
        />
        <DelegasiPanelPerusahaan
          companyAdmins={companyAdmins} perPerusahaan={perPerusahaan} adaKandidat={kandidatPerusahaan.length > 0}
          idSaya={idSaya} sibuk={sibuk} onAngkat={() => setCompanyTerbuka(true)} onCabut={cabutCompany}
        />
      </div>

      <ModalAngkatPlatform
        terbuka={platformTerbuka} onTutup={() => setPlatformTerbuka(false)} sibuk={sibuk}
        kandidat={kandidatPlatform} calon={calonPlatform} setCalon={setCalonPlatform} onAngkat={angkatPlatform}
      />
      <ModalAngkatPerusahaan
        terbuka={companyTerbuka} onTutup={() => setCompanyTerbuka(false)} sibuk={sibuk}
        kandidat={kandidatPerusahaan} calon={calonUser} setCalon={setCalonUser}
        perusahaan={perusahaanAktif} calonPerusahaan={calonPerusahaan} setCalonPerusahaan={setCalonPerusahaan}
        onAngkat={angkatCompany}
      />
      {dialog}
    </div>
  );
}
