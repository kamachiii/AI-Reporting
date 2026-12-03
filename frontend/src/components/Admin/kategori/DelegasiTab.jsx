import { useCallback, useEffect, useMemo, useState } from 'react';
import {
  Building2, Loader2, RefreshCw, ShieldCheck, ShieldPlus, Trash2, User, UserCog,
} from 'lucide-react';

import { api } from '../../../services/api';
import { notify } from '../../../utils/notification';
import useKonfirmasi from '../../../hooks/useKonfirmasi';
import ResourceError from '../common/ResourceError';
import ModalFrame from '../common/ModalFrame';
import PemilihData from '../common/PemilihData';
import { inisial, warnaAvatar } from '../../../utils/inisial';

const LABEL_BADGE = 'inline-flex items-center gap-1 rounded-full border border-hairline px-2 py-0.5 text-[11px] font-medium';

function pesanGalat(error, bawaan) {
  return error?.response?.data?.detail || bawaan;
}

function BarisAdmin({ username, meta, badge, saya, onCabut, sibuk, labelCabut }) {
  const awal = inisial(username);
  return (
    <li className="flex items-center gap-3 px-4 py-3 transition-colors hover:bg-canvas/50">
      <span
        aria-hidden="true"
        style={warnaAvatar(username)}
        className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full font-mono text-[11px] font-semibold"
      >
        {awal}
      </span>
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-center gap-2">
          <p className="truncate text-sm font-medium text-ink">{username}</p>
          {saya && (
            <span className={`${LABEL_BADGE} border-primary/30 bg-primary/5 text-primary`}>Anda</span>
          )}
          {badge && (
            <span className={`${LABEL_BADGE} border-hairline bg-surface-soft text-muted`}>{badge}</span>
          )}
        </div>
        <p className="mt-0.5 truncate text-xs text-muted">{meta}</p>
      </div>
      {onCabut && (
        <button
          type="button"
          onClick={onCabut}
          disabled={sibuk}
          aria-label={labelCabut}
          title={labelCabut}
          className="inline-flex h-8 shrink-0 items-center justify-center gap-1.5 rounded-md border border-hairline px-2 text-xs text-muted transition-colors hover:border-error/40 hover:bg-error/5 hover:text-error disabled:opacity-50 sm:px-2.5"
        >
          <Trash2 size={14} aria-hidden="true" />
          <span className="hidden sm:inline">Cabut</span>
        </button>
      )}
    </li>
  );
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

  const muat = useCallback(async () => {
    const [p, c, u, k] = await Promise.all([
      api.getPlatformAdmins(), api.getCompanyAdmins(), api.getUsers(), api.getCompanies(),
    ]);
    setPlatform(Array.isArray(p?.items) ? p.items.filter((row) => row.is_active !== false) : []);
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

  const penggunaAktif = useMemo(
    () => users.filter((u) => u.is_active !== false && u.role !== 'admin'),
    [users],
  );
  const idPlatform = useMemo(
    () => new Set(platform.map((row) => row.user_id)), [platform],
  );
  const idAdminPerusahaan = useMemo(
    () => new Set(companyAdmins.map((row) => row.user_id)), [companyAdmins],
  );

  // Admin platform tidak boleh dirangkap admin perusahaan (backend menolak),
  // jadi kandidat yang sudah memegang salah satunya tidak ditawarkan.
  const kandidatPlatform = penggunaAktif.filter(
    (u) => !idPlatform.has(u.id) && !idAdminPerusahaan.has(u.id),
  );
  const kandidatPerusahaan = penggunaAktif.filter((u) => !idPlatform.has(u.id));
  const perusahaanAktif = companies.filter((k) => k.is_active !== false);
  const idSaya = user?.id ?? user?.user_id ?? null;
  const perPerusahaan = useMemo(() => {
    const peta = new Map();
    for (const row of companyAdmins) {
      if (!peta.has(row.company_code)) {
        peta.set(row.company_code, { kode: row.company_code, nama: row.company_name || row.company_code, baris: [] });
      }
      peta.get(row.company_code).baris.push(row);
    }
    return [...peta.values()];
  }, [companyAdmins]);

  const angkatPlatform = async () => {
    if (!calonPlatform) return;
    setSibuk(true);
    try {
      await api.angkatPlatformAdmin(Number(calonPlatform));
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
      await api.cabutPlatformAdmin(row.user_id);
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
      await api.angkatCompanyAdmin(Number(calonUser), calonPerusahaan);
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
      await api.cabutCompanyAdmin(row.user_id, row.company_code);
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
      <div className="flex items-center gap-2 text-sm text-muted">
        <Loader2 size={16} className="animate-spin" /> Memuat delegasi...
      </div>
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
        <button
          type="button"
          onClick={segarkan}
          disabled={sibuk}
          className="inline-flex shrink-0 items-center justify-center gap-2 rounded-md border border-hairline px-3 py-2 text-xs text-body hover:bg-surface-soft disabled:opacity-50"
        >
          <RefreshCw size={13} className={sibuk ? 'animate-spin' : ''} aria-hidden="true" /> Segarkan
        </button>
      </div>

      <div className="grid items-start gap-4 xl:grid-cols-2">
        <section className="flex min-w-0 flex-col rounded-xl border border-hairline bg-surface">
          <header className="flex flex-wrap items-start gap-x-3 gap-y-3 border-b border-hairline px-4 py-4">
            <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-surface-soft text-muted">
              <ShieldCheck size={16} aria-hidden="true" />
            </span>
            <div className="min-w-[12rem] flex-1">
              <div className="flex flex-wrap items-center gap-2">
                <h3 className="text-sm font-semibold text-ink">Admin sistem</h3>
                <span className={`${LABEL_BADGE} border-hairline text-muted`}>{platform.length} akun</span>
              </div>
              <p className="mt-0.5 text-xs leading-relaxed text-muted">
                Akses penuh ke semua perusahaan: kategori, pemetaan objek, dan delegasi.
              </p>
            </div>
            {root && (
              <button
                type="button"
                onClick={() => setPlatformTerbuka(true)}
                disabled={!kandidatPlatform.length}
                title={kandidatPlatform.length ? 'Angkat admin sistem' : 'Semua akun aktif sudah menjadi admin'}
                className="inline-flex shrink-0 items-center gap-1.5 rounded-md bg-primary px-3 py-2 text-xs font-semibold text-on-primary hover:bg-primary/90 disabled:cursor-not-allowed disabled:bg-surface-soft disabled:text-muted"
              >
                <ShieldPlus size={13} aria-hidden="true" /> Angkat admin sistem
              </button>
            )}
          </header>
          {platform.length ? (
            <ul className="divide-y divide-hairline">
              {platform.map((row) => (
                <BarisAdmin
                  key={row.user_id}
                  username={row.username}
                  saya={row.user_id === idSaya}
                  meta="Akses penuh ke semua perusahaan"
                  labelCabut={`Cabut ${row.username} dari admin sistem`}
                  sibuk={sibuk}
                  onCabut={root ? () => cabutPlatform(row) : undefined}
                />
              ))}
            </ul>
          ) : (
            <div className="px-4 py-10 text-center">
              <ShieldCheck size={20} className="mx-auto text-muted" aria-hidden="true" />
              <p className="mt-2 text-sm font-medium text-ink">Belum ada admin sistem tambahan</p>
              <p className="mt-1 text-xs text-muted">Akun admin utama tetap memegang akses ini.</p>
            </div>
          )}
          {!root && (
            <p className="border-t border-hairline px-4 py-3 text-xs text-muted">
              Hanya akun admin utama yang bisa mengangkat atau mencabut admin sistem.
            </p>
          )}
        </section>

        <section className="flex min-w-0 flex-col rounded-xl border border-hairline bg-surface">
          <header className="flex flex-wrap items-start gap-x-3 gap-y-3 border-b border-hairline px-4 py-4">
            <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-surface-soft text-muted">
              <Building2 size={16} aria-hidden="true" />
            </span>
            <div className="min-w-[12rem] flex-1">
              <div className="flex flex-wrap items-center gap-2">
                <h3 className="text-sm font-semibold text-ink">Admin perusahaan</h3>
                <span className={`${LABEL_BADGE} border-hairline text-muted`}>{companyAdmins.length} penugasan</span>
              </div>
              <p className="mt-0.5 text-xs leading-relaxed text-muted">
                Mengelola role dan kategori untuk perusahaannya; tidak melihat daftar objek.
              </p>
            </div>
            <button
              type="button"
              onClick={() => setCompanyTerbuka(true)}
              disabled={!kandidatPerusahaan.length}
              title={kandidatPerusahaan.length ? 'Angkat admin perusahaan' : 'Semua akun aktif sudah menjadi admin sistem'}
              className="inline-flex shrink-0 items-center gap-1.5 rounded-md bg-primary px-3 py-2 text-xs font-semibold text-on-primary hover:bg-primary/90 disabled:cursor-not-allowed disabled:bg-surface-soft disabled:text-muted"
            >
              <ShieldPlus size={13} aria-hidden="true" /> Angkat admin perusahaan
            </button>
          </header>
          {companyAdmins.length ? (
            <div>
              {perPerusahaan.map((grup) => (
                <div key={grup.kode} className="border-b border-hairline last:border-b-0">
                  <div className="flex items-center justify-between gap-2 bg-surface-soft/60 px-4 py-1.5 text-[11px] font-medium text-muted">
                    <span className="truncate">{grup.nama} <span className="font-mono font-normal">({grup.kode})</span></span>
                    <span className="shrink-0 tabular-nums">{grup.baris.length} admin</span>
                  </div>
                  <ul className="divide-y divide-hairline">
                    {grup.baris.map((row) => {
                      const cabangRow = row.branch_codes || [];
                      return (
                        <BarisAdmin
                          key={`${row.user_id}-${row.company_code}`}
                          username={row.username}
                          saya={row.user_id === idSaya}
                          badge={cabangRow.length ? `Cabang ${cabangRow.join(', ')}` : 'Seluruh perusahaan'}
                          meta={cabangRow.length ? 'Hanya mengelola cabang tersebut' : 'Mengelola semua cabang perusahaan'}
                          labelCabut={`Cabut ${row.username} dari ${row.company_code}`}
                          sibuk={sibuk}
                          onCabut={() => cabutCompany(row)}
                        />
                      );
                    })}
                  </ul>
                </div>
              ))}
            </div>
          ) : (
            <div className="px-4 py-10 text-center">
              <Building2 size={20} className="mx-auto text-muted" aria-hidden="true" />
              <p className="mt-2 text-sm font-medium text-ink">Belum ada admin perusahaan</p>
              <p className="mt-1 text-xs text-muted">Angkat satu akun untuk mengelola role perusahaannya.</p>
            </div>
          )}
        </section>
      </div>

      <ModalFrame
        open={platformTerbuka}
        onClose={() => setPlatformTerbuka(false)}
        sibuk={sibuk}
        labelId="judul-angkat-platform"
        panelClassName="max-w-md"
      >
        {platformTerbuka && (
          <div className="w-full space-y-4 rounded-lg bg-surface p-5 shadow-lg">
            <div>
              <h3 id="judul-angkat-platform" className="text-sm font-semibold text-ink">Angkat admin sistem</h3>
              <p className="mt-1 text-xs leading-relaxed text-muted">
                Akun ini mendapat akses ke semua perusahaan. Akun yang sudah menjadi
                admin perusahaan tidak bisa dirangkap.
              </p>
            </div>
            <div className="text-xs text-muted">
              <span className="mb-1 block">Pengguna</span>
              <PemilihData
                label="Pengguna"
                judul="Pilih pengguna"
                ikon={User}
                nilai={calonPlatform}
                pilihan={kandidatPlatform.map((u) => ({ value: String(u.id), label: u.username, hint: u.role }))}
                onPilih={setCalonPlatform}
                cariPlaceholder="Cari username atau role"
                cadangan="Pilih pengguna..."
                kelasTombol="w-full"
              />
            </div>
            {!kandidatPlatform.length && (
              <p className="rounded-md border border-hairline bg-surface-soft px-3 py-2 text-xs text-muted">
                Semua akun aktif sudah menjadi admin sistem atau admin perusahaan.
              </p>
            )}
            <div className="flex items-center justify-end gap-2 border-t border-hairline pt-3">
              <button type="button" onClick={() => setPlatformTerbuka(false)}
                className="rounded-md border border-hairline px-3 py-2 text-xs hover:bg-surface-soft">
                Batal
              </button>
              <button type="button" onClick={angkatPlatform} disabled={sibuk || !calonPlatform}
                className="inline-flex items-center gap-2 rounded-md bg-primary px-3 py-2 text-xs font-semibold text-on-primary disabled:opacity-50">
                {sibuk ? <Loader2 size={13} className="animate-spin" /> : <ShieldPlus size={13} />} Angkat admin
              </button>
            </div>
          </div>
        )}
      </ModalFrame>

      <ModalFrame
        open={companyTerbuka}
        onClose={() => setCompanyTerbuka(false)}
        sibuk={sibuk}
        labelId="judul-angkat-perusahaan"
        panelClassName="max-w-md"
      >
        {companyTerbuka && (
          <div className="w-full space-y-4 rounded-lg bg-surface p-5 shadow-lg">
            <div>
              <h3 id="judul-angkat-perusahaan" className="text-sm font-semibold text-ink">Angkat admin perusahaan</h3>
              <p className="mt-1 text-xs leading-relaxed text-muted">
                Wewenang berlaku untuk seluruh cabang perusahaan yang dipilih.
              </p>
            </div>
            <div className="text-xs text-muted">
              <span className="mb-1 block">Pengguna</span>
              <PemilihData
                label="Pengguna"
                judul="Pilih pengguna"
                ikon={User}
                nilai={calonUser}
                pilihan={kandidatPerusahaan.map((u) => ({ value: String(u.id), label: u.username, hint: u.role }))}
                onPilih={setCalonUser}
                cariPlaceholder="Cari username atau role"
                cadangan="Pilih pengguna..."
                kelasTombol="w-full"
              />
            </div>
            <div className="text-xs text-muted">
              <span className="mb-1 block">Perusahaan</span>
              <PemilihData
                label="Perusahaan"
                judul="Pilih perusahaan"
                ikon={Building2}
                nilai={calonPerusahaan}
                pilihan={perusahaanAktif.map((k) => ({ value: k.code, label: k.name, hint: k.code }))}
                onPilih={setCalonPerusahaan}
                cariPlaceholder="Cari nama atau kode perusahaan"
                cadangan="Pilih perusahaan..."
                kelasTombol="w-full"
              />
            </div>
            <div className="flex items-center justify-end gap-2 border-t border-hairline pt-3">
              <button type="button" onClick={() => setCompanyTerbuka(false)}
                className="rounded-md border border-hairline px-3 py-2 text-xs hover:bg-surface-soft">
                Batal
              </button>
              <button type="button" onClick={angkatCompany} disabled={sibuk || !calonUser || !calonPerusahaan}
                className="inline-flex items-center gap-2 rounded-md bg-primary px-3 py-2 text-xs font-semibold text-on-primary disabled:opacity-50">
                {sibuk ? <Loader2 size={13} className="animate-spin" /> : <UserCog size={13} />} Angkat admin
              </button>
            </div>
          </div>
        )}
      </ModalFrame>
      {dialog}
    </div>
  );
}