import { useCallback, useEffect, useState } from 'react';
import { Loader2, RefreshCw, ShieldPlus, Trash2, UserCog } from 'lucide-react';

import { api } from '../../../services/api';
import { notify } from '../../../utils/notification';
import useKonfirmasi from '../../../hooks/useKonfirmasi';
import ResourceError from '../common/ResourceError';
import PemilihData from '../common/PemilihData';

const LABEL_BADGE = 'inline-flex items-center gap-1 rounded-full border border-hairline px-2 py-0.5 text-[11px] font-medium';

function pesanGalat(error, bawaan) {
  return error?.response?.data?.detail || bawaan;
}

export default function DelegasiTab({ user }) {
  // Pengangkatan/pencabutan admin platform hanya untuk akun admin utama.
  // Sembunyikan aksinya, jangan biarkan pengguna menekan tombol lalu kena 403.
  const root = user?.is_root_admin === true || user?.role === 'admin';
  const { tanya, dialog } = useKonfirmasi();
  const [platform, setPlatform] = useState([]);
  const [companyAdmins, setCompanyAdmins] = useState([]);
  const [users, setUsers] = useState([]);
  const [companies, setCompanies] = useState([]);
  const [userId, setUserId] = useState('');
  const [companyCode, setCompanyCode] = useState('');
  const [memuat, setMemuat] = useState(true);
  const [sibuk, setSibuk] = useState(false);
  const [galat, setGalat] = useState('');

  const muat = useCallback(async () => {
    const [p, c, u, k] = await Promise.all([
      api.getPlatformAdmins(), api.getCompanyAdmins(), api.getUsers(), api.getCompanies(),
    ]);
    setPlatform(Array.isArray(p?.items) ? p.items : []);
    setCompanyAdmins(Array.isArray(c?.items) ? c.items : []);
    setUsers(Array.isArray(u) ? u : []);
    setCompanies(Array.isArray(k) ? k : []);
  }, []);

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

  const angkatPlatform = async () => {
    if (!userId) return notify.error('Pilih pengguna dulu.');
    setSibuk(true);
    try {
      await api.angkatPlatformAdmin(Number(userId));
      setUserId('');
      await muat();
      notify.success('Admin platform ditambahkan.');
    } catch (error) {
      notify.error(pesanGalat(error, 'Gagal mengangkat admin platform.'));
    } finally {
      setSibuk(false);
    }
  };

  const cabutPlatform = async (row) => {
    const ya = await tanya({
      judul: 'Cabut admin platform',
      pesan: `"${row.username}" tidak akan bisa lagi membuka menu admin sistem.`
        + ' Penugasan perusahaannya, bila ada, tetap berlaku.',
      teksYa: 'Cabut akses',
    });
    if (!ya) return;
    setSibuk(true);
    try {
      await api.cabutPlatformAdmin(row.user_id);
      await muat();
      notify.success('Akses admin platform dicabut.');
    } catch (error) {
      notify.error(pesanGalat(error, 'Gagal mencabut admin platform.'));
    } finally {
      setSibuk(false);
    }
  };

  const angkatCompany = async () => {
    if (!userId || !companyCode) return notify.error('Pilih pengguna dan perusahaan dulu.');
    setSibuk(true);
    try {
      await api.angkatCompanyAdmin(Number(userId), companyCode);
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
      await api.cabutCompanyAdmin(row.user_id, row.company_code);
      await muat();
      notify.success('Wewenang admin perusahaan dicabut.');
    } catch (error) {
      notify.error(pesanGalat(error, 'Gagal mencabut admin perusahaan.'));
    } finally {
      setSibuk(false);
    }
  };

  if (memuat) return <div className="flex items-center gap-2 text-sm text-muted"><Loader2 size={16} className="animate-spin" /> Memuat delegasi…</div>;
  if (galat) return <ResourceError title="Data delegasi belum bisa dimuat" description={galat} onRetry={segarkan} busy={sibuk} />;

  const penggunaAktif = users.filter((u) => u.is_active !== false);

  return (
    <div className="space-y-6">
      <section className="rounded-lg border border-hairline">
        <header className="flex flex-wrap items-center gap-3 border-b border-hairline px-4 py-3">
          <UserCog size={16} className="text-muted" aria-hidden="true" />
          <div className="min-w-0 flex-1">
            <h3 className="text-sm font-semibold text-ink">Admin platform (admin sistem)</h3>
            <p className="text-xs text-muted">Boleh mengelola kategori, pemetaan objek, dan delegasi. Pengangkatan/pencabutan hanya oleh akun admin utama.</p>
          </div>
          <button type="button" onClick={segarkan} disabled={sibuk} className="inline-flex items-center gap-2 rounded-md border border-hairline px-3 py-2 text-xs hover:bg-surface-soft disabled:opacity-50">
            <RefreshCw size={13} className={sibuk ? 'animate-spin' : ''} /> Segarkan
          </button>
        </header>
        <div className="relative overflow-x-auto">
          <table className="w-full text-xs">
            <thead className="bg-surface-soft text-left text-muted"><tr><th className="px-4 py-2">Pengguna</th><th className="px-4 py-2">Role akun</th><th className="px-4 py-2">Status</th><th className="px-4 py-2" /></tr></thead>
            <tbody>
              {platform.map((row) => (
                <tr key={row.user_id} className="border-t border-hairline">
                  <td className="px-4 py-2 text-ink">{row.username}</td>
                  <td className="px-4 py-2 font-mono text-muted">{row.role}</td>
                  <td className="px-4 py-2"><span className={`${LABEL_BADGE} ${row.is_active ? 'border-success/30 text-success' : 'border-error/30 text-error'}`}>{row.is_active ? 'aktif' : 'nonaktif'}</span></td>
                  <td className="px-4 py-2 text-right">
                    {row.is_active && root && (
                      <button type="button" onClick={() => cabutPlatform(row)} disabled={sibuk} className="inline-flex items-center gap-1 text-muted hover:text-error" aria-label={`Cabut ${row.username}`}>
                        <Trash2 size={13} /> Cabut
                      </button>
                    )}
                  </td>
                </tr>
              ))}
              {platform.length === 0 && <tr><td colSpan={4} className="px-4 py-6 text-center text-muted">Belum ada delegasi admin platform.</td></tr>}
            </tbody>
          </table>
        </div>
        {root ? (
          <div className="flex flex-wrap items-end gap-2 border-t border-hairline px-4 py-3">
            <div className="text-xs text-muted">
              <span className="mb-1 block">Pengguna</span>
              <PemilihData
                label="Pengguna"
                judul="Pilih pengguna"
                nilai={userId}
                pilihan={penggunaAktif.map((u) => ({ value: String(u.id), label: u.username, hint: u.role }))}
                onPilih={setUserId}
                cariPlaceholder="Cari username atau role"
                cadangan="Pilih pengguna…"
                kelasTombol="min-w-[200px]"
                lebarDaftar="max-w-lg"
              />
            </div>
            <button type="button" onClick={angkatPlatform} disabled={sibuk || !userId} className="inline-flex items-center gap-2 rounded-md bg-primary px-3 py-2 text-xs font-semibold text-white disabled:opacity-50">
              <ShieldPlus size={13} /> Angkat admin platform
            </button>
          </div>
        ) : (
          <p className="border-t border-hairline px-4 py-3 text-xs text-muted">
            Hanya akun admin utama yang bisa mengangkat atau mencabut admin platform. Kamu tetap bisa mengelola admin perusahaan di bawah.
          </p>
        )}
      </section>

      <section className="rounded-lg border border-hairline">
        <header className="border-b border-hairline px-4 py-3">
          <h3 className="text-sm font-semibold text-ink">Admin perusahaan</h3>
          <p className="text-xs text-muted">Admin perusahaan mengelola role & pemilihan kategori untuk perusahaannya; tidak melihat daftar objek.</p>
        </header>
        <div className="relative overflow-x-auto">
          <table className="w-full text-xs">
            <thead className="bg-surface-soft text-left text-muted"><tr><th className="px-4 py-2">Pengguna</th><th className="px-4 py-2">Perusahaan</th><th className="px-4 py-2">Status</th><th className="px-4 py-2" /></tr></thead>
            <tbody>
              {companyAdmins.map((row) => (
                <tr key={`${row.user_id}-${row.company_code}`} className="border-t border-hairline">
                  <td className="px-4 py-2 text-ink">{row.username}</td>
                  <td className="px-4 py-2">{row.company_name || row.company_code} <span className="font-mono text-[11px] text-muted">{row.company_code}</span></td>
                  <td className="px-4 py-2"><span className={`${LABEL_BADGE} ${row.is_active ? 'border-success/30 text-success' : 'border-error/30 text-error'}`}>{row.is_active ? 'aktif' : 'nonaktif'}</span></td>
                  <td className="px-4 py-2 text-right">
                    {row.is_active && (
                      <button type="button" onClick={() => cabutCompany(row)} disabled={sibuk} className="inline-flex items-center gap-1 text-muted hover:text-error" aria-label={`Cabut ${row.username} dari ${row.company_code}`}>
                        <Trash2 size={13} /> Cabut
                      </button>
                    )}
                  </td>
                </tr>
              ))}
              {companyAdmins.length === 0 && <tr><td colSpan={4} className="px-4 py-6 text-center text-muted">Belum ada admin perusahaan.</td></tr>}
            </tbody>
          </table>
        </div>
        <div className="flex flex-wrap items-end gap-2 border-t border-hairline px-4 py-3">
          <div className="text-xs text-muted">
            <span className="mb-1 block">Pengguna</span>
            <PemilihData
              label="Pengguna"
              judul="Pilih pengguna"
              nilai={userId}
              pilihan={penggunaAktif.map((u) => ({ value: String(u.id), label: u.username, hint: u.role }))}
              onPilih={setUserId}
              cariPlaceholder="Cari username atau role"
              cadangan="Pilih pengguna…"
              kelasTombol="min-w-[200px]"
              lebarDaftar="max-w-lg"
            />
          </div>
          <div className="text-xs text-muted">
            <span className="mb-1 block">Perusahaan</span>
            <PemilihData
              label="Perusahaan"
              judul="Pilih perusahaan"
              nilai={companyCode}
              pilihan={companies.filter((k) => k.is_active !== false)
                .map((k) => ({ value: k.code, label: k.name, hint: k.code }))}
              onPilih={setCompanyCode}
              cariPlaceholder="Cari nama atau kode perusahaan"
              cadangan="Pilih perusahaan…"
              kelasTombol="min-w-[200px]"
              lebarDaftar="max-w-lg"
            />
          </div>
          <button type="button" onClick={angkatCompany} disabled={sibuk || !userId || !companyCode} className="inline-flex items-center gap-2 rounded-md bg-primary px-3 py-2 text-xs font-semibold text-white disabled:opacity-50">
            <ShieldPlus size={13} /> Angkat admin perusahaan
          </button>
        </div>
      </section>
      {dialog}
    </div>
  );
}
